import json,re
from datetime import timedelta
from functools import wraps
from django.contrib.auth import authenticate,login,logout,get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import JsonResponse,HttpResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from django.db import IntegrityError,DatabaseError,transaction,connection
from django.db.models import Q,Count,Max,Func,IntegerField
from django.db.models.functions import Coalesce,Left
import logging
logger=logging.getLogger(__name__)
from django.shortcuts import get_object_or_404
from .models import Profile,Job,SavedJob,Resume,SearchRun,AIUsage,FeedCache,SiteSettings
from .services.matching import match, compile_profile
from .services.lifecycle import active_filter
from .services.cv_import import import_cv
from django.core.cache import cache
from .services.aggregation import refresh
from .services.integrations import configs,PUBLIC_JOB_PROVIDERS,is_job_provider_configured
from .services.resumes import base_resume,draft,pdf,reference,sanitized_resume,validate_photo,safe_filename,TEMPLATES
def error(message,status=400): return JsonResponse({"error":message},status=status)
def read(request):
    obj=json.loads(request.body or b"{}")
    if not isinstance(obj,dict): raise ValueError("Expected a JSON object.")
    return obj
def authenticated(fn):
    @wraps(fn)
    def wrapped(request,*args,**kwargs):
        if not request.user.is_authenticated:return error("Sign in to continue.",401)
        try:return fn(request,*args,**kwargs)
        except (ValueError,ValidationError,TypeError,AttributeError) as e: return error(str(e)[:300])
    return wrapped
def reserve_ai(user):
    import os
    limit=max(1,int(os.getenv("AI_DAILY_LIMIT", "10")))
    with transaction.atomic():
        get_user_model().objects.select_for_update().get(pk=user.pk)
        count=AIUsage.objects.filter(user=user,created_at__gte=timezone.now()-timedelta(days=1)).count()
        if count>=limit: raise ValueError("Daily AI request limit reached. You can still edit and download manually.")
        AIUsage.objects.create(user=user)
def get_profile(user): return Profile.objects.get_or_create(user=user)[0]
SITE_SETTINGS_CACHE_KEY="site-settings-hide-sources-v1"
def sources_hidden():
    cached=cache.get(SITE_SETTINGS_CACHE_KEY)
    if cached is not None: return cached
    val=bool(SiteSettings.load().hide_source_data)
    cache.set(SITE_SETTINGS_CACHE_KEY,val,60)
    return val
def _cached_active_jobs(now,include_discoveries=False):
    base_qs=Job.objects.filter(active_filter(now))
    if not include_discoveries: base_qs=base_qs.filter(discovery=False)
    sig=base_qs.aggregate(c=Count("id"),m=Max("id"),ls=Max("last_seen"))
    total=sig["c"] or 0
    if total==0: return [],False
    ls_key=sig["ls"].strftime("%Y%m%d%H%M%S%f") if sig["ls"] else "none"
    ck=f"active-jobs-v2:{1 if include_discoveries else 0}:{total}:{sig['m']}:{ls_key}"
    rows=cache.get(ck)
    if rows is None:
        rows=list(base_qs.defer("description","fingerprint").annotate(_short_desc=Left("description",600)))
        for j in rows:
            j.description=j._short_desc or ""
        cache.set(ck,rows,600)
    return rows,True
def job_data(j,hide_sources=False):
    excluded={"providerJobId","providerCountry","provider"}
    if hide_sources: excluded.add("applyOptions")
    return {**{k:v for k,v in j.metadata.items() if k not in excluded}, "expires":j.expires_at or j.metadata.get("expires",""),"id":j.pk,"title":j.title,"company":j.company,"location":j.location,"url":j.url,"description":j.description,"source":"" if hide_sources else j.source,"sources":[] if hide_sources else j.sources,"mode":j.mode,"employment":j.employment,"posted":j.posted,"last_seen":j.last_seen,"discovery":j.discovery}
def resume_data(r):
    extra = {}
    if r.job_id and r.job:
        extra = {"job_title": r.job.title, "job_company": r.job.company, "job_description": r.job.description}
    return {"id":r.pk,"job_id":r.job_id,"updated_at":r.updated_at,**extra,**r.data}
@ensure_csrf_cookie
@require_http_methods(["GET"])
def session(request):
    if request.user.is_authenticated:
        user_data={"name":request.user.first_name,"email":request.user.email,"admin":request.user.is_staff}
        prof_data=get_profile(request.user).data
    else:
        user_data=None
        prof_data=None
    return JsonResponse({"user":user_data,"profile":prof_data,"hide_source_data":sources_hidden()})
@require_http_methods(["GET","POST"])
def site_settings(request):
    s=SiteSettings.load()
    if request.method=="POST":
        if not request.user.is_authenticated: return error("Sign in to continue.",401)
        if not request.user.is_staff: return error("Admin access required.",403)
        try:
            d=read(request)
            if "hide_source_data" in d:
                s.hide_source_data=bool(d["hide_source_data"])
                s.save()
        except (ValueError,TypeError) as e:
            return error(str(e)[:300])
    return JsonResponse({"hide_source_data":s.hide_source_data})
@require_http_methods(["POST"])
def sign_in(request):
    try:
        d=read(request); user=authenticate(request,username=str(d.get("email","")).strip().lower(),password=d.get("password",""))
        if not user:return error("Invalid email or password.",401)
        login(request,user);return JsonResponse({"ok":True})
    except (ValueError,TypeError):return error("Invalid credentials.")
@require_http_methods(["POST"])
def register(request):
    try:
        d=read(request);email=str(d.get("email","")).strip().lower();name=str(d.get("name","")).strip()[:150];pw=str(d.get("password",""))
        from django.core.validators import validate_email
        validate_email(email); validate_password(pw)
        if len(email)>150:return error("Email is too long.")
        user=get_user_model().objects.create_user(username=email,email=email,password=pw,first_name=name)
        Profile.objects.create(user=user,data={"name":name,"email":email});login(request,user);return JsonResponse({"ok":True},status=201)
    except IntegrityError:return error("This email already has an account.",409)
    except (ValueError,ValidationError) as e:return error("; ".join(e.messages) if isinstance(e,ValidationError) else str(e))
@require_http_methods(["POST"])
def sign_out(request):logout(request);return JsonResponse({"ok":True})
@authenticated
@require_http_methods(["GET","PUT"])
def profile(request):
    p=get_profile(request.user)
    if request.method=="PUT":
        d=read(request);
        if not all(str(d.get(k,'')).strip() for k in ('name','role','skills')):return error('Full name, target role and skills are required.')
        fields=("name","email","phone","location","role","skills","summary","experience","education","projects","certifications","languages","links","interests","years","seniority","work_mode","employment","preferred_location")
        p.data={k:str(d.get(k,""))[:12000] for k in fields};p.data["photo"]=validate_photo(d.get("photo"));p.data["consent"]=bool(d.get("consent"));p.save()
    return JsonResponse(p.data)
from collections import Counter
from .services.matching import match, compile_profile, VOCAB, mentions

CATEGORY_RULES = [
    ("AI & Machine Learning", r"\b(ai|artificial intelligence|machine learning|ml|llm|deep learning|data scientist|nlp|computer vision|mlops)\b"),
    ("Software & Full-Stack", r"\b(software|full[- ]?stack|frontend|front[- ]?end|backend|back[- ]?end|developer|engineer|react|python|java|node|typescript|mobile|ios|android)\b"),
    ("Cloud, DevOps & Security", r"\b(devops|cloud|sre|site reliability|kubernetes|aws|azure|gcp|security|cybersecurity|infrastructure|platform)\b"),
    ("Data & Analytics", r"\b(data analyst|data engineer|analytics|bi\b|business intelligence|sql|tableau|power bi)\b"),
    ("Product & Design", r"\b(product manager|product owner|ux|ui|designer|design|figma|researcher)\b"),
    ("Marketing & Growth", r"\b(marketing|seo|growth|content|social media|brand|communications|copywriter)\b"),
    ("Sales & Customer Success", r"\b(sales|account executive|business development|customer success|support|recruiter|talent|hr|human resources)\b"),
    ("Finance & Operations", r"\b(finance|accountant|accounting|operations|project manager|program manager|analyst|legal|compliance)\b"),
]

FUTURE_OUTLOOK = [
    {
        "field": "AI Engineering & Applied ML",
        "momentum": "High growth",
        "outlook": "Strong hiring expansion across SaaS, healthcare, and fintech for engineers who can integrate LLMs, build evaluation pipelines, and ship reliable AI features.",
        "where": "Remote-first tech startups, US & EU hubs, and enterprise digital teams",
        "skills": ["Python", "Machine Learning", "REST API", "Cloud", "Docker"],
    },
    {
        "field": "Cloud, Platform & Cybersecurity",
        "momentum": "High growth",
        "outlook": "Sustained demand for engineers securing cloud infrastructure, automating CI/CD, and managing scalable distributed systems.",
        "where": "Financial services, enterprise software, and global remote teams",
        "skills": ["AWS", "Kubernetes", "Terraform", "Linux", "Docker"],
    },
    {
        "field": "Full-Stack Product Engineering",
        "momentum": "Strong demand",
        "outlook": "Companies increasingly prefer versatile engineers who can own end-to-end features across modern frontend frameworks and resilient backend APIs.",
        "where": "Growth-stage startups, product studios, and hybrid tech hubs",
        "skills": ["TypeScript", "React", "Node.js", "PostgreSQL", "GraphQL"],
    },
    {
        "field": "Data & Analytics Engineering",
        "momentum": "Strong demand",
        "outlook": "Organizations investing in AI and automation need clean data pipelines, analytics modeling, and decision-ready BI dashboards.",
        "where": "E-commerce, logistics, fintech, and healthcare companies",
        "skills": ["SQL", "Python", "Data Analysis", "Power BI", "PostgreSQL"],
    },
    {
        "field": "Product Design & UX Systems",
        "momentum": "Steady growth",
        "outlook": "High demand for product designers who combine user research, design systems, and AI-assisted prototyping to simplify complex workflows.",
        "where": "Consumer apps, B2B SaaS, and remote design teams",
        "skills": ["Figma", "UX Design", "Communication", "Testing"],
    },
    {
        "field": "Technical Operations & Growth",
        "momentum": "Rising",
        "outlook": "Roles blending technical literacy with operations, revenue analytics, and customer success continue to open strong career ladders.",
        "where": "B2B SaaS, marketplaces, and distributed global employers",
        "skills": ["Project Management", "SQL", "Excel", "Salesforce", "SEO"],
    },
]

STATS_CACHE_KEY = "market-stats-v1"
STATS_CACHE_TTL = 60 * 60 * 24 * 7  # 1 week


@authenticated
@require_http_methods(["GET"])
def market_stats(request):
    force_refresh = request.GET.get("refresh") == "1"
    if not force_refresh:
        cached = cache.get(STATS_CACHE_KEY)
        if cached is not None:
            return JsonResponse(cached)
    now = timezone.now()
    active_jobs, _ = _cached_active_jobs(now, include_discoveries=False)
    total = len(active_jobs)
    cat_counts = Counter()
    loc_counts = Counter()
    mode_counts = Counter()
    skill_counts = Counter()
    company_counts = Counter()
    for j in active_jobs:
        title_desc = f"{j.title or ''} {j.description or ''}".lower()
        title_lower = (j.title or "").lower()
        matched_cat = False
        for name, pattern in CATEGORY_RULES:
            if re.search(pattern, title_lower) or re.search(pattern, title_desc[:500]):
                cat_counts[name] += 1
                matched_cat = True
                break
        if not matched_cat:
            cat_counts["Other Roles"] += 1
        loc = (j.location or "").strip()
        if loc:
            short_loc = loc.split(",")[0].strip()[:48]
            loc_counts[short_loc or "Remote / Global"] += 1
        elif (j.mode or "").lower() == "remote":
            loc_counts["Remote / Global"] += 1
        m = (j.mode or "Unspecified").strip() or "Unspecified"
        mode_counts[m] += 1
        if j.company and j.company.lower() != "unconfirmed":
            company_counts[j.company.strip()[:60]] += 1
        for sk in VOCAB:
            if mentions(sk, title_desc):
                skill_counts[sk] += 1

    categories = [
        {"name": k, "count": v, "share": round((v / total) * 100) if total else 0}
        for k, v in cat_counts.most_common(6)
    ]
    locations = [
        {"name": k, "count": v, "share": round((v / total) * 100) if total else 0}
        for k, v in loc_counts.most_common(6)
    ]
    modes = [
        {"name": k, "count": v, "share": round((v / total) * 100) if total else 0}
        for k, v in mode_counts.most_common(4)
    ]
    top_skills = [
        {"name": k.title() if len(k) > 3 else k.upper(), "count": v}
        for k, v in skill_counts.most_common(12)
    ]
    top_companies = [
        {"name": k, "count": v}
        for k, v in company_counts.most_common(6)
    ]
    payload = {
        "total_active_jobs": total,
        "categories": categories,
        "locations": locations,
        "modes": modes,
        "top_skills": top_skills,
        "top_companies": top_companies,
        "predictions": FUTURE_OUTLOOK,
        "ai_disclaimer": "These stats and forecasts are estimates from current job listings, so double-check details before making career decisions.",
        "updated_at": now.isoformat(),
    }
    cache.set(STATS_CACHE_KEY, payload, STATS_CACHE_TTL)
    return JsonResponse(payload)

@authenticated
@require_http_methods(["GET"])
def source_status(request):
    now=timezone.now()
    hide_sources=sources_hidden()
    run=SearchRun.objects.filter(user=request.user).order_by("-created_at").first()
    cs=configs()
    models_list=[{"name":c["label"],"provider":c["provider"],"model":c["model"],"vision":c["vision"],"configured":bool(c["key"])} for c in cs if c["provider"] in ("openai","groq","gemini")]
    if hide_sources:
        return JsonResponse({
            "sources":[],
            "models":models_list,
            "last_run":[],
            "last_updated":None,
            "hide_source_data":True,
        })
    active_counts=dict(Job.objects.filter(active_filter(now)).values_list("source").annotate(c=Count("id")))
    # Latest FeedCache per source without transferring the multi-MB rows JSON payload
    len_fn="jsonb_array_length" if connection.vendor=="postgresql" else "json_array_length"
    latest_cache={}
    for row in FeedCache.objects.annotate(row_count=Func("rows",function=len_fn,output_field=IntegerField())).values("source","fetched_at","row_count").order_by("-fetched_at"):
        if row["source"] not in latest_cache:
            latest_cache[row["source"]]=row
    run_map={s.get("source"):dict(s) for s in (run.statuses if run else []) if isinstance(s,dict) and s.get("source")}
    merged_run=[]
    available_sources=[]
    for c in cs:
        if c["provider"] in ("openai","groq","gemini"): continue
        if not is_job_provider_configured(c): continue
        name=c["label"]
        st=run_map.get(name)
        fc=latest_cache.get(name)
        if fc and (not st or st.get("status")=="unavailable" or not st.get("time") or fc["fetched_at"].isoformat()>str(st.get("time"))):
            st={"source":name,"status":"cached","count":fc["row_count"] or 0,"time":fc["fetched_at"].isoformat()}
        if st and st.get("status")=="unavailable":
            continue
        available_sources.append({"name":name,"provider":c["provider"],"configured":True,"active_jobs":active_counts.get(name,0)})
        if st:
            merged_run.append(st)
    latest_time=run.created_at if run else None
    if latest_cache:
        newest_fc=max(fc["fetched_at"] for fc in latest_cache.values())
        if not latest_time or newest_fc>latest_time: latest_time=newest_fc
    return JsonResponse({
        "sources":available_sources,
        "models":models_list,
        "last_run":merged_run,
        "last_updated":latest_time,
        "hide_source_data":False,
    })
@require_http_methods(["POST"])
def public_sync(request):
    # Anonymous visitors can trigger only the free shared feeds, at most hourly.
    if request.GET.get("auto")=="1" and Job.objects.filter(active_filter(timezone.now())).exists():
        return JsonResponse({"statuses":[],"message":"Showing stored active listings."})
    if not cache.add("public-job-refresh-v1",True,3600):
        return JsonResponse({"statuses":[],"message":"Shared feed already checked; showing stored current listings."})
    try: return JsonResponse({"statuses":refresh(None,{},public=True)})
    except DatabaseError: return error("Job refresh temporarily unavailable.",503)
@authenticated
@require_http_methods(["POST"])
def cv_import(request):
    file=request.FILES.get("cv"); ai=request.POST.get("ai_consent")=="1"
    if not file:return error("Upload a CV first.")
    if ai:reserve_ai(request.user)
    values,method=import_cv(file,ai,configs() if ai else ())
    if not values:return error("No profile fields found. Try a different CV or fill your profile manually.")
    return JsonResponse({"fields":values,"method":method})
@authenticated
@require_http_methods(["POST"])
def sync(request):
    if request.GET.get("auto")=="1" and Job.objects.filter(active_filter(timezone.now())).exists():
        return JsonResponse({"statuses":[],"message":"Showing stored active listings."})
    prof=get_profile(request.user); p=prof.data
    if not p.get("role") or not p.get("skills"): p={}
    last=SearchRun.objects.filter(user=request.user).order_by("-created_at").first()
    if last and last.created_at>=prof.updated_at and timezone.now()-last.created_at<timedelta(seconds=30):return JsonResponse({"statuses":last.statuses,"message":"Recent refresh reused."})
    try: return JsonResponse({"statuses":refresh(request.user,p)})
    except DatabaseError:
        logger.exception("Job refresh database operation failed")
        return error("Job refresh temporarily busy. Existing matches remain available; retry shortly.",503)
def profile_match(request):
    p=get_profile(request.user).data if request.user.is_authenticated else {}
    return p if p.get("role") and p.get("skills") else {}
def scored(j,p,saved,compiled=None,hide_sources=False):
    d=job_data(j,hide_sources=hide_sources)
    score=match(d,p,compiled=compiled) if p else {"score":None,"matched":[],"gaps":[],"reasons":[],"related":False,"compatible":False}
    return {**d,**score,"saved":j.pk in saved}
_SEN_JUNIOR_RE=re.compile(r"\b(junior|jr\.?|entry[- ]level|graduate|associate|intern|internship)\b")
_SEN_SENIOR_RE=re.compile(r"\b(senior|sr\.?|staff|principal)\b")
_SEN_LEAD_RE=re.compile(r"\b(lead|team lead|tech lead|head of|engineering manager|manager|director|architect|principal)\b")
_SEN_MID_RE=re.compile(r"\b(mid[- ]?level|intermediate|medior)\b")
_SEN_NOT_MID_RE=re.compile(r"\b(junior|jr\.?|entry[- ]level|intern|internship|senior|sr\.?|staff|principal|lead|director|vp|head of)\b")
_EMP_WS_RE=re.compile(r"[-_\s]+")
_EMP_FULL_RE=re.compile(r"\b(full[\s-]?time|fulltime|permanent)\b")
_EMP_PART_RE=re.compile(r"\b(part[\s-]?time|parttime)\b")
_EMP_CONTRACT_RE=re.compile(r"\b(contract|contractor|freelance|temporary|consulting)\b")
_EMP_INTERN_RE=re.compile(r"\b(intern|internship)\b")

_COUNTRY_GROUPS=(
    ("united states","usa","us","u.s.","u.s.a.","america"),
    ("united kingdom","uk","gb","great britain","britain","england","scotland","wales"),
    ("united arab emirates","uae","dubai","abu dhabi"),
    ("pakistan","pk","lahore","karachi","islamabad","rawalpindi","faisalabad","multan","peshawar","quetta","sialkot","gujranwala","hyderabad","abbottabad","bahawalpur","sargodha","sukkur","gujrat","mardan","kasur","sahiwal","mirpur","gilgit","skardu","punjab","sindh","kpk","khyber pakhtunkhwa","balochistan","azad kashmir","ajk","wah","taxila","sheikhupura","jhelum","rahim yar khan","dera ghazi khan","larkana","nawabshah","swat","kohat","muzaffarabad","attock","chakwal"),
    ("germany","deutschland"),
    ("netherlands","nederland","holland"),
    ("switzerland","schweiz","suisse","svizzera"),
    ("austria","österreich","osterreich"),
    ("spain","españa","espana"),
    ("italy","italia"),
    ("poland","polska"),
    ("brazil","brasil"),
    ("sweden","sverige"),
    ("norway","norge"),
    ("denmark","danmark"),
    ("finland","suomi"),
    ("belgium","belgië","belgie","belgique"),
    ("czech republic","czechia"),
    ("south korea","korea"),
)
_COUNTRY_CODE_MAP={
    "us":"united states","gb":"united kingdom","uk":"united kingdom","ae":"united arab emirates",
    "de":"germany","nl":"netherlands","ch":"switzerland","at":"austria","es":"spain",
    "it":"italy","pl":"poland","br":"brazil","se":"sweden","no":"norway","dk":"denmark",
    "fi":"finland","be":"belgium","cz":"czech republic","kr":"south korea","in":"india",
    "pk":"pakistan","ca":"canada","au":"australia","fr":"france","ie":"ireland",
    "sg":"singapore","jp":"japan","nz":"new zealand","za":"south africa","mx":"mexico",
    "pt":"portugal","sa":"saudi arabia","tr":"turkey","eg":"egypt","ng":"nigeria",
}
_COUNTRY_ALIAS_MAP={}
for _grp in _COUNTRY_GROUPS:
    for _term in _grp:
        _COUNTRY_ALIAS_MAP[_term]=_grp

def _location_terms(value):
    raw=re.sub(r"\s+"," ",str(value or "").strip().lower())
    if not raw: return ()
    terms=[raw]
    if raw in _COUNTRY_CODE_MAP:
        terms.append(_COUNTRY_CODE_MAP[raw])
    for t in list(terms):
        if t in _COUNTRY_ALIAS_MAP:
            terms.extend(_COUNTRY_ALIAS_MAP[t])
    # Avoid matching English preposition "in" as free text
    return tuple(dict.fromkeys(t for t in terms if t and t!="in"))

def _matches_location(j, query):
    raw=re.sub(r"\s+"," ",str(query or "").strip().lower())
    if not raw: return True
    loc=(j.location or "").lower()
    meta_country=str(j.metadata.get("providerCountry") or j.metadata.get("country") or "").strip().lower()
    if meta_country and (meta_country==raw or _COUNTRY_CODE_MAP.get(meta_country)==raw or _COUNTRY_CODE_MAP.get(raw)==meta_country):
        return True
    if not loc: return False
    terms=_location_terms(raw)
    if len(raw)>=3 and raw in loc:
        return True
    for term in terms:
        if len(term)<=3:
            if re.search(r"(?<![a-z])"+re.escape(term)+r"(?![a-z])",loc):
                return True
        elif term in loc:
            return True
    return False

def _is_remote_job(j):
    if (j.mode or "").strip().lower()=="remote":
        return True
    loc=(j.location or "").lower()
    return any(tok in loc for tok in ("remote","worldwide","anywhere","global"))

def _parse_location_parts(raw):
    parts=[x.strip() for x in str(raw or "").split(",") if x.strip()]
    if not parts:
        return "","",""
    if len(parts)==1:
        return "","",parts[0]
    if len(parts)==2:
        return parts[0],"",parts[1]
    return parts[0],parts[1],parts[-1]

def _for_me_location_tier(j, user_city, user_region, user_country):
    if user_city and _matches_location(j, user_city):
        return 3
    if user_region and _matches_location(j, user_region):
        return 2
    if user_country and _matches_location(j, user_country):
        return 2
    if _is_remote_job(j):
        return 1
    return 0

def _client_ip(request):
    xff=request.META.get("HTTP_X_FORWARDED_FOR","")
    ip=(xff.split(",")[0] if xff else request.META.get("REMOTE_ADDR","")).strip()
    if not ip or ip in ("127.0.0.1","::1","localhost") or ip.startswith(("10.","192.168.","172.16.","172.17.","172.18.","172.19.","172.2","172.30.","172.31.")):
        return ""
    return ip

@require_http_methods(["GET"])
def user_location(request):
    import requests as http_requests
    lat_raw=request.GET.get("lat","").strip()
    lon_raw=request.GET.get("lon","").strip()
    city=""; region=""; country=""; country_code=""
    if lat_raw and lon_raw:
        try:
            lat=round(float(lat_raw),2); lon=round(float(lon_raw),2)
            if -90<=lat<=90 and -180<=lon<=180:
                ck=f"geo-rev:{lat}:{lon}"
                cached=cache.get(ck)
                if cached is not None:
                    return JsonResponse(cached)
                resp=http_requests.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={"format":"jsonv2","lat":lat,"lon":lon,"zoom":10,"addressdetails":1},
                    headers={"User-Agent":"Carrerlyst/1.0 (job-search-location)","Accept-Language":"en"},
                    timeout=4,
                )
                if resp.ok:
                    addr=(resp.json() or {}).get("address") or {}
                    city=addr.get("city") or addr.get("town") or addr.get("village") or addr.get("municipality") or addr.get("county") or ""
                    region=addr.get("state") or addr.get("region") or ""
                    country=addr.get("country") or ""
                    country_code=(addr.get("country_code") or "").upper()
                    if country or city:
                        label=", ".join(x for x in (city,country) if x)
                        payload={"city":city,"region":region,"country":country,"country_code":country_code,"label":label,"source":"gps"}
                        cache.set(ck,payload,3600)
                        return JsonResponse(payload)
        except Exception:
            pass
    ip=_client_ip(request)
    ck=f"geo-ip:{ip or 'self'}"
    cached=cache.get(ck)
    if cached is not None:
        return JsonResponse(cached)
    try:
        url=f"https://ipwho.is/{ip}" if ip else "https://ipwho.is/"
        resp=http_requests.get(url,timeout=4,headers={"Accept":"application/json"})
        if resp.ok:
            data=resp.json() or {}
            if data.get("success",True):
                city=str(data.get("city") or "").strip()
                region=str(data.get("region") or "").strip()
                country=str(data.get("country") or "").strip()
                country_code=str(data.get("country_code") or "").strip().upper()
                if country or city:
                    label=", ".join(x for x in (city,country) if x)
                    payload={"city":city,"region":region,"country":country,"country_code":country_code,"label":label,"source":"ip"}
                    cache.set(ck,payload,1800)
                    return JsonResponse(payload)
    except Exception:
        pass
    if request.user.is_authenticated:
        prof=get_profile(request.user).data
        fallback=str(prof.get("location") or prof.get("preferred_location") or "").strip()
        if fallback:
            parts=[x.strip() for x in fallback.split(",") if x.strip()]
            country=parts[-1] if parts else fallback
            city=parts[0] if len(parts)>1 else ""
            return JsonResponse({"city":city,"region":"","country":country,"country_code":"","label":fallback,"source":"profile"})
    return JsonResponse({"city":"","region":"","country":"","country_code":"","label":"","source":"none"})

def _matches_seniority(j, seniority):
    s = seniority.strip().lower()
    if not s:
        return True
    title = (j.title or "").lower()
    meta_level = str(j.metadata.get("seniority") or j.metadata.get("level") or "").lower()
    text = f"{title} {meta_level}"
    if s == "junior":
        return bool(_SEN_JUNIOR_RE.search(text))
    if s == "senior":
        return bool(_SEN_SENIOR_RE.search(text))
    if s == "lead":
        return bool(_SEN_LEAD_RE.search(text))
    if s == "mid":
        if _SEN_MID_RE.search(f"{text} {(j.description or '').lower()}"):
            return True
        return not bool(_SEN_NOT_MID_RE.search(text))
    return True

def _matches_employment(j, employment):
    emp = employment.strip().lower()
    if not emp:
        return True
    raw = _EMP_WS_RE.sub(" ", (j.employment or "").lower()).strip()
    haystack = raw or f"{(j.title or '').lower()} {(j.description or '').lower()}"
    if emp == "full-time":
        return bool(_EMP_FULL_RE.search(haystack))
    if emp == "part-time":
        return bool(_EMP_PART_RE.search(haystack))
    if emp == "contract":
        return bool(_EMP_CONTRACT_RE.search(haystack))
    if emp == "internship":
        return bool(_EMP_INTERN_RE.search(haystack))
    return emp in haystack

def _sort_key_for(sort_mode):
    if sort_mode == "latest":
        return lambda pair: (pair[1]["posted"] or pair[1]["last_seen"], pair[1]["score"] or 0, pair[0])
    if sort_mode == "nearby":
        return lambda pair: (pair[0], pair[1]["score"] or 0, pair[1]["posted"] or pair[1]["last_seen"])
    return lambda pair: (pair[1]["score"] or 0, pair[0], pair[1]["posted"] or pair[1]["last_seen"])

@require_http_methods(["GET"])
def jobs(request):
    p=profile_match(request); q=request.GET.get("q","").lower().strip()[:150]; country=request.GET.get("country","").strip()[:100]; user_city=request.GET.get("user_city","").strip()[:100]; user_region=request.GET.get("user_region","").strip()[:100]; user_country=request.GET.get("user_country","").strip()[:100]; mode=request.GET.get("mode",""); broad=request.GET.get("broader")=="1"; saved_only=request.GET.get("saved")=="1"; discoveries=request.GET.get("discoveries")=="1"; source=request.GET.get("source",""); seniority=request.GET.get("seniority","").strip(); employment=request.GET.get("employment","").strip(); date_days=request.GET.get("date","").strip(); sort=request.GET.get("sort","").strip().lower()
    if sort not in ("latest","best_match","nearby"): sort=""
    browse=request.GET.get("all")=="1" or not p
    if saved_only and not request.user.is_authenticated:return error("Sign in to see saved jobs.",401)
    try:page=max(1,int(request.GET.get("page",1)))
    except ValueError: return error("Invalid page.")
    size=24
    saved=set(SavedJob.objects.filter(user=request.user).values_list("job_id",flat=True)) if request.user.is_authenticated else set()
    now=timezone.now()
    needs_user_loc=(p and not browse and not saved_only and not country) or sort=="nearby"
    if needs_user_loc and not (user_city or user_region or user_country):
        raw_prof=p or (get_profile(request.user).data if request.user.is_authenticated else {})
        p_loc=str(raw_prof.get("location") or raw_prof.get("preferred_location") or "").strip()
        if p_loc:
            user_city,user_region,user_country=_parse_location_parts(p_loc)
        else:
            user_country="Pakistan"
    has_user_loc=bool(user_city or user_region or user_country)
    effective_p=p
    if p and not browse and not saved_only:
        if country:
            effective_p={**p,"preferred_location":country}
        elif has_user_loc:
            effective_p={**p,"preferred_location":""}
    cp=compile_profile(effective_p) if effective_p else None
    hide_sources=sources_hidden()
    if hide_sources: source=""
    scope="all" if browse else "broader" if broad else "strict"
    mode_lower=mode.strip().lower()
    words=q.split()
    cutoff=now-timedelta(days=int(date_days)) if date_days in ("1","7","30") else None

    def _matches_base_filters(j):
        if saved_only and j.pk not in saved: return False
        if mode_lower and (j.mode or "").strip().lower()!=mode_lower: return False
        if cutoff:
            dt=j.posted or j.last_seen
            if not dt or dt<cutoff: return False
        if words:
            hay=f"{j.title or ''} {j.company or ''} {j.description or ''} {j.location or ''}".lower()
            if not all(w in hay for w in words): return False
        return True

    if browse or saved_only:
        effective_sort=sort or "latest"
        if (effective_sort=="latest" or (effective_sort=="best_match" and not effective_p)) and not source and not seniority and not employment and not country:
            active_qs=Job.objects.filter(active_filter(now))
            qs=active_qs
            if saved_only:qs=qs.filter(pk__in=saved)
            if not discoveries and not saved_only:qs=qs.filter(discovery=False)
            if mode:qs=qs.filter(mode__iexact=mode)
            if cutoff:qs=qs.filter(Q(posted__gte=cutoff)|Q(posted__isnull=True,last_seen__gte=cutoff))
            for word in words: qs=qs.filter(Q(title__icontains=word)|Q(company__icontains=word)|Q(description__icontains=word)|Q(location__icontains=word))
            ordered_qs=qs.annotate(sort_date=Coalesce("posted","last_seen")).order_by("-sort_date","-id")
            total=ordered_qs.count()
            has_stored_jobs=True if total>0 else active_qs.exists()
            page_jobs=list(ordered_qs[(page-1)*size:page*size])
            items=[scored(j,effective_p,saved,compiled=cp,hide_sources=hide_sources) for j in page_jobs]
            return JsonResponse({"items":items,"total":total,"match_scope":scope,"page":page,"pages":max(1,(total+size-1)//size),"has_stored_jobs":has_stored_jobs})
        cached_jobs,has_stored_jobs=_cached_active_jobs(now,include_discoveries=discoveries or saved_only)
        if not has_stored_jobs and not (discoveries or saved_only):
            has_stored_jobs=Job.objects.filter(active_filter(now)).exists()
        if effective_sort=="latest" or (effective_sort=="best_match" and not effective_p):
            filtered=[
                j for j in cached_jobs
                if _matches_base_filters(j)
                and (not source or source in j.sources or source==j.source)
                and (not seniority or _matches_seniority(j,seniority))
                and (not employment or _matches_employment(j,employment))
                and (not country or _matches_location(j,country))
            ]
            filtered.sort(key=lambda j:(j.posted or j.last_seen,j.pk),reverse=True)
            total=len(filtered)
            items=[scored(j,effective_p,saved,compiled=cp,hide_sources=hide_sources) for j in filtered[(page-1)*size:page*size]]
        else:
            pairs=[]
            for j in cached_jobs:
                if not _matches_base_filters(j):continue
                if source and source not in j.sources and source!=j.source:continue
                if seniority and not _matches_seniority(j,seniority):continue
                if employment and not _matches_employment(j,employment):continue
                if country and not _matches_location(j,country):continue
                loc_tier=_for_me_location_tier(j,user_city,user_region,user_country) if has_user_loc else 0
                pairs.append((loc_tier,scored(j,effective_p,saved,compiled=cp,hide_sources=hide_sources)))
            pairs.sort(key=_sort_key_for(effective_sort),reverse=True)
            total=len(pairs)
            items=[pair[1] for pair in pairs[(page-1)*size:page*size]]
        return JsonResponse({"items":items,"total":total,"match_scope":scope,"page":page,"pages":max(1,(total+size-1)//size),"has_stored_jobs":has_stored_jobs})
    cached_jobs,has_stored_jobs=_cached_active_jobs(now,include_discoveries=discoveries)
    if not has_stored_jobs and not discoveries:
        has_stored_jobs=Job.objects.filter(active_filter(now)).exists()
    effective_sort=sort or "best_match"
    result=[]; related=[]; fallback=[]
    for j in cached_jobs:
        if not _matches_base_filters(j):continue
        if source and source not in j.sources and source!=j.source:continue
        if seniority and not _matches_seniority(j,seniority):continue
        if employment and not _matches_employment(j,employment):continue
        if country:
            if not _matches_location(j,country):continue
            loc_tier=_for_me_location_tier(j,user_city,user_region,user_country) if (effective_sort=="nearby" and has_user_loc) else 2
        elif has_user_loc:
            loc_tier=_for_me_location_tier(j,user_city,user_region,user_country)
            if loc_tier==0:continue
        else:
            loc_tier=0
        item=scored(j,effective_p,saved,compiled=cp,hide_sources=hide_sources)
        if not item["related"]:
            fallback.append((loc_tier,item))
            continue
        if not broad and not item["compatible"]:
            fallback.append((loc_tier,item))
            continue
        if not broad and item["score"]<35:related.append((loc_tier,item));continue
        result.append((loc_tier,item))
    sk=_sort_key_for(effective_sort)
    result.sort(key=sk,reverse=True)
    related.sort(key=sk,reverse=True)
    fallback.sort(key=sk,reverse=True)
    if result:
        combined=result+related
    elif related:
        combined=related
        scope="related"
    else:
        combined=fallback
        scope="related"
    ordered_items=[pair[1] for pair in combined]
    return JsonResponse({"items":ordered_items[(page-1)*size:page*size],"total":len(ordered_items),"match_scope":scope,"page":page,"pages":max(1,(len(ordered_items)+size-1)//size),"has_stored_jobs":has_stored_jobs})
@require_http_methods(["GET"])
def job_detail(request,pk):
    j=Job.objects.filter(active_filter(timezone.now()),pk=pk).first()
    if not j:return error("This listing is no longer available.",404)
    saved={pk} if request.user.is_authenticated and SavedJob.objects.filter(user=request.user,job_id=pk).exists() else set()
    return JsonResponse(scored(j,profile_match(request),saved,hide_sources=sources_hidden()))
@authenticated
@require_http_methods(["POST"])
def save_job(request,pk):
    j=get_object_or_404(Job,active_filter(timezone.now()),pk=pk);obj,created=SavedJob.objects.get_or_create(user=request.user,job=j)
    if not created:obj.delete()
    return JsonResponse({"saved":created})
@authenticated
@require_http_methods(["GET","POST"])
def resumes(request):
    if request.method=="GET":return JsonResponse({"items":[resume_data(r) for r in Resume.objects.filter(user=request.user).select_related("job").order_by("-updated_at")[:100]]})
    d=read(request);p=get_profile(request.user).data
    if not p.get("role") or not p.get("skills"):return error("Complete your role and skills first.")
    j=get_object_or_404(Job,active_filter(timezone.now()),pk=d["job_id"],discovery=False) if d.get("job_id") else None
    jd=job_data(j) if j else None
    if not jd and isinstance(d.get("custom_job"),dict):
        cj=d["custom_job"]
        cj_title=str(cj.get("title") or "").strip()[:160]
        cj_company=str(cj.get("company") or "").strip()[:120]
        cj_desc=str(cj.get("description") or "").strip()[:8000]
        if cj_title or cj_desc:
            jd={"title":cj_title or p.get("role","Target Role"),"company":cj_company,"description":cj_desc}
    r=base_resume(p,jd,d.get("template","classic")); warning=""
    if d.get("ai") and p.get("consent"):
        try:
            reserve_ai(request.user)
            ai_goal=(
                "Auto-customize this resume to maximize interview callbacks for the target job posting. "
                "Include ONLY verified skills directly relevant to this job (omit unrelated extra skills), "
                "tailor the headline and summary, and sharpen experience and project bullets to highlight "
                "the strongest job-relevant impact truthfully."
                if jd
                else "Create a polished, high-impact, recruiter-ready profile resume with focused relevant skills and strong action-oriented bullets."
            )
            r=draft(p,jd,r,ai_goal,"",[],configs())
        except ValueError as e: warning=str(e)
    obj=Resume.objects.create(user=request.user,job=j,data=r)
    return JsonResponse({**resume_data(obj),"warning":warning},status=201)
@authenticated
@require_http_methods(["GET","PUT","DELETE"])
def resume_detail(request,pk):
    r=get_object_or_404(Resume,pk=pk,user=request.user)
    if request.method=="DELETE":r.delete();return JsonResponse({"ok":True})
    if request.method=="PUT":r.data=sanitized_resume(read(request),r.data);r.save()
    return JsonResponse(resume_data(r))
@authenticated
@require_http_methods(["POST"])
def revise(request,pk):
    r=get_object_or_404(Resume,pk=pk,user=request.user);p=get_profile(request.user).data
    if not p.get("consent"):return error("Enable AI drafting consent in your profile first.",403)
    prompt=request.POST.get("prompt",""); file=request.FILES.get("reference")
    if not prompt and not file:return error("Enter a revision prompt or attach a reference.")
    if file and not request.POST.get("reference_consent"):return error("Confirm permission to send the reference to the configured AI provider.")
    text,images=reference(file);reserve_ai(request.user);data=draft(p,job_data(r.job) if r.job else None,r.data,prompt,text,images,configs())
    # Create a new version; original is retained.
    obj=Resume.objects.create(user=request.user,job=r.job,data=data)
    return JsonResponse(resume_data(obj),status=201)
@authenticated
@require_http_methods(["POST"])
def duplicate_resume(request,pk):
    r=get_object_or_404(Resume,pk=pk,user=request.user)
    copy_data={**r.data,"sections":dict(r.data.get("sections",{})),"approved":False}
    base_title=str(copy_data.get("title") or "Resume").strip()
    if not base_title.endswith("(Copy)"):
        copy_data["title"]=f"{base_title} (Copy)"[:200]
    obj=Resume.objects.create(user=request.user,job=r.job,data=copy_data)
    return JsonResponse(resume_data(obj),status=201)

@authenticated
@require_http_methods(["GET"])
def export_pdf(request,pk):
    r=get_object_or_404(Resume,pk=pk,user=request.user)
    if not r.data.get("approved"):return error("Review and approve your resume before exporting.")
    fname=safe_filename(r.data.get("title") or r.data.get("name"),"Resume")
    response=HttpResponse(pdf(r.data),content_type="application/pdf")
    response["Content-Disposition"]=f'attachment; filename="{fname}.pdf"'
    return response

@authenticated
@require_http_methods(["GET"])
def export_image(request,pk):
    import fitz
    r=get_object_or_404(Resume,pk=pk,user=request.user)
    if not r.data.get("approved"):return error("Review and approve your resume before exporting.")
    fname=safe_filename(r.data.get("title") or r.data.get("name"),"Resume")
    with fitz.open(stream=pdf(r.data),filetype="pdf") as doc:
        pix=doc[0].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
        png=pix.tobytes("png")
    response=HttpResponse(png,content_type="image/png")
    response["Content-Disposition"]=f'attachment; filename="{fname}-Page-1.png"'
    return response
