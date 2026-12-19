"""Approved API adapters. No HTML scraping or fabricated jobs."""
import concurrent.futures,gzip,json,re,html,time,random
from urllib.request import Request,urlopen
from urllib.parse import urlencode,quote,urlsplit
from urllib.error import HTTPError,URLError
from .matching import clean,skills,fingerprint
from .lifecycle import is_job_closed
RETRYABLE_HTTP={429,500,502,503,504}
def http(url,params=None,data=None,key=None,timeout=14,headers_extra=None,retries=2):
    if params: url+="?"+urlencode(params)
    headers={"Accept":"application/json","Accept-Encoding":"gzip","User-Agent":"Carrerlyst/2.0 (job search application)"}
    if data is not None: headers["Content-Type"]="application/json"
    if key: headers["Authorization"]="Bearer "+key.strip()
    if headers_extra: headers.update(headers_extra)
    payload=json.dumps(data).encode() if data is not None else None
    last_exc=None
    for attempt in range(retries+1):
        try:
            with urlopen(Request(url,data=payload,headers=headers),timeout=timeout) as resp:
                b=resp.read(16*1024*1024+1)
                if len(b)>16*1024*1024: raise ValueError("Response too large")
                if (resp.headers.get("Content-Encoding") or "").lower()=="gzip":
                    b=gzip.decompress(b)
                    if len(b)>16*1024*1024: raise ValueError("Response too large")
                return json.loads(b)
        except HTTPError as exc:
            last_exc=exc
            if exc.code in RETRYABLE_HTTP and attempt<retries:
                time.sleep(min(3.0,0.4*(2**attempt)+random.uniform(0.05,0.2)))
                continue
            raise
        except (URLError,TimeoutError,OSError) as exc:
            last_exc=exc
            if attempt<retries:
                time.sleep(min(2.5,0.35*(2**attempt)+random.uniform(0.05,0.2)))
                continue
            raise
    if last_exc: raise last_exc
    raise ValueError("HTTP request failed")
def description_text(value):
    text=str(value or "")[:100000]
    for _ in range(3):
        decoded=html.unescape(text)
        if decoded==text: break
        text=decoded
    text=re.sub(r"<!--.*?-->|<(script|style|noscript|svg|template)\b[^>]*>.*?</\1\s*>"," ",text,flags=re.I|re.S)
    text=re.sub(r"<li\b[^>]*>","\n• ",text,flags=re.I)
    text=re.sub(r"<br\b[^>]*>","\n",text,flags=re.I)
    text=re.sub(r"</(?:h[1-6]|p|ul|ol|div|section)\s*>","\n\n",text,flags=re.I)
    text=re.sub(r"</?[a-z][^<>]*>","",text,flags=re.I)
    text=re.sub(r"[^\S\n]+"," ",text)
    return re.sub(r"\n{3,}","\n\n",re.sub(r" *\n *","\n",text)).strip()
def safe_url(value):
    try:
        url=str(value or "").strip()[:1000]; u=urlsplit(url)
        return url if u.scheme=="https" and u.hostname and not u.username and not u.password else ""
    except ValueError: return ""
def metadata(raw):
    # Only provider-supplied fields; no inferred salary or category.
    salary=raw.get("salary") or raw.get("salary_text") or raw.get("salaryText") or ""
    if isinstance(salary,dict):
        salary=" ".join(str(x) for x in [salary.get("currency",""),salary.get("min",""),salary.get("max",""),salary.get("period","")] if x)
    if not salary:
        lo=raw.get("annualSalaryMin") or raw.get("salary_min") or raw.get("minSalary"); hi=raw.get("annualSalaryMax") or raw.get("salary_max") or raw.get("maxSalary")
        if lo or hi:
            period=raw.get("salaryPeriod") or ("per year" if raw.get("annualSalaryMin") or raw.get("annualSalaryMax") else "")
            salary=" ".join(str(x) for x in [raw.get("annualSalaryCurrency") or raw.get("salary_currency") or raw.get("currency") or "", " – ".join(str(x) for x in [lo,hi] if x), period] if x)
    expires=next((raw.get(k) for k in ("expiryDate","expiry_date","expirationDate","expiration_date","expires_at","expiresAt","expires","deadline","application_deadline","applicationDeadline","closing_date","closingDate","last_date","lastDate","validThrough","valid_through","close_date","closeDate","end_date","endDate","job_expiration_datetime_utc","job_expiration_timestamp") if raw.get(k)),"")
    raw_level=raw.get("jobLevel") or raw.get("seniority") or ""
    if isinstance(raw_level,list): raw_level=", ".join(str(x) for x in raw_level if x)
    raw_ind=raw.get("jobIndustry") or raw.get("industry") or ((raw.get("category") or {}).get("label","") if isinstance(raw.get("category"),dict) else raw.get("category")) or raw.get("parentCategories") or ""
    if isinstance(raw_ind,list): raw_ind=", ".join(str(x) for x in raw_ind if x)
    raw_tags=raw.get("tags") if isinstance(raw.get("tags"),list) else raw.get("categories") if isinstance(raw.get("categories"),list) else []
    meta={"salary":clean(salary)[:300],"level":clean(raw_level)[:100],"industry":clean(raw_ind)[:180],"expires":clean(expires)[:80],"tags":[clean(x)[:100] for x in raw_tags[:30]],"applyUrl":safe_url(raw.get("applyUrl") or raw.get("apply_url") or raw.get("application_url") or raw.get("applicationUrl") or raw.get("applicationLink"))}
    if is_job_closed(raw=raw): meta["closed"]=True
    return meta
def row(source,title,company,location,url,description="",mode="",employment="",posted=None,discovery=False,raw=None):
    title=clean(title)[:220]; company=clean(company)[:220] or "Unconfirmed"; location=clean(location)[:220]; url=safe_url(url)
    if not title or not url: return None
    if not mode:
        txt=(title+" "+location).lower()
        mode="Remote" if "remote" in txt or "worldwide" in txt else "Hybrid" if "hybrid" in txt else ""
    if not employment and re.search(r"\b(intern|internship)\b",title.lower()):
        employment="Internship"
    desc=description_text(description)
    meta=metadata(raw or {});meta["descriptionTruncated"]=len(desc)>16000
    return dict(fingerprint=fingerprint(title,company,location,url),title=title,company=company,location=location,url=url,description=desc[:16000],source=source,sources=[source],mode=mode,employment=clean(employment)[:80],posted=str(posted or ""),discovery=discovery,metadata=meta)
def query_for(profile):
    role=clean(profile.get("role"))[:100]
    terms=[role,*skills(profile.get("skills"))[:3]]
    return ",".join(x for x in terms if len(x)>=2)[:140],role,clean(profile.get("preferred_location"))[:100] or ("Remote" if profile.get("work_mode")=="Remote" else "")
def fetch(c,p):
    provider=c["provider"]; source=c["label"]; opts=c.get("options") or {}; key=c.get("key",""); tag,role,loc=query_for(p); out=[]
    if provider=="jobicy":
        # A single supported keyword, not a combined comma-separated query.
        raw_jobs=[]; fetched=False
        calls=[({"count":100},14)]
        industries=opts.get("industries") or []
        if isinstance(industries,str): industries=[x.strip() for x in industries.split(",") if x.strip()]
        for ind in list(industries)[:6]:
            calls.append(({"count":100,"industry":str(ind).strip()[:40]},12))
        if role and len(role)>=3: calls.append(({"count":100,"tag":role[:50]},12))
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(6,len(calls))) as pool:
            futs=[pool.submit(http,"https://jobicy.com/api/jobs",params,timeout=to) for params,to in calls]
            for f in futs:
                try:
                    data=f.result()
                    raw_jobs.extend(data.get("jobs",[])); fetched=True
                except Exception: pass
        if not fetched: raise ValueError("Jobicy feed unavailable")
        unique={x.get("url"):x for x in raw_jobs if x.get("url")}
        out=[row(source,x.get("jobTitle"),x.get("companyName"),x.get("jobGeo") or "Worldwide",x.get("url"),x.get("jobDescription") or x.get("jobExcerpt"),"Remote",", ".join(x.get("jobType",[]) if isinstance(x.get("jobType"),list) else [str(x.get("jobType",""))]),x.get("pubDate"),raw=x) for x in unique.values()]
    elif provider=="arbeitnow":
        records=[]; pages=max(1,min(4,int(opts.get("pages",2))))
        pool=concurrent.futures.ThreadPoolExecutor(max_workers=pages)
        try:
            futs=[pool.submit(http,"https://www.arbeitnow.com/api/job-board-api",{"page":pg} if pg>1 else None,timeout=25,retries=1) for pg in range(1,pages+1)]
            fetched=False
            for idx,fut in enumerate(futs):
                try:
                    data=fut.result(timeout=28)
                    batch=data.get("data",[]) if isinstance(data,dict) else []
                    if batch:
                        records.extend(batch); fetched=True
                except Exception:
                    if idx==0 and not fetched: raise
        finally:
            pool.shutdown(wait=False,cancel_futures=True)
        unique={x.get("url") or x.get("slug"):x for x in records if isinstance(x,dict) and (x.get("url") or x.get("slug"))}
        out=[row(source,x.get("title"),x.get("company_name"),x.get("location") or ("Remote" if x.get("remote") else ""),x.get("url"),x.get("description"),"Remote" if x.get("remote") else "",", ".join(x.get("job_types",[])),x.get("created_at"),raw=x) for x in unique.values()]
    elif provider=="himalayas":
        records=[]; cursor=None; pages=max(1,min(5,int(opts.get("pages",3))))
        for i in range(pages):
            params={"limit":20}
            if cursor: params["cursor"]=cursor
            try:
                data=http("https://himalayas.app/jobs/api",params,key=key or None,timeout=14 if i==0 else 10,retries=1)
            except Exception:
                if i==0: raise
                break
            batch=data.get("jobs") if isinstance(data,dict) else []
            if not isinstance(batch,list) or not batch: break
            records.extend(batch)
            cursor=data.get("nextCursor")
            if not cursor: break
        unique={x.get("guid") or x.get("applicationLink"):x for x in records if isinstance(x,dict) and (x.get("guid") or x.get("applicationLink"))}
        out=[row(source,x.get("title"),x.get("companyName"),", ".join(x.get("locationRestrictions") or []) or "Worldwide",x.get("applicationLink") or x.get("guid"),x.get("description") or x.get("excerpt"),"Remote",x.get("employmentType") or "",x.get("pubDate"),raw=x) for x in unique.values()]
    elif provider=="remoteok":
        data=http("https://remoteok.com/api",key=key or None,timeout=16)
        records=[x for x in (data if isinstance(data,list) else []) if isinstance(x,dict) and x.get("position")]
        out=[row(source,x.get("position"),x.get("company"),x.get("location") or "Worldwide",x.get("url") or x.get("apply_url"),x.get("description"),"Remote","",x.get("date") or x.get("epoch"),raw=x) for x in records]
    elif provider=="linkedin":
        from .scraper import fetch_linkedin
        out=fetch_linkedin(c,p,row,clean,skills)
    elif provider=="linkedin_posts":
        from .scraper import fetch_linkedin_posts
        out=fetch_linkedin_posts(c,p,row,clean)
    elif provider=="mustakbil":
        from .scraper import fetch_mustakbil
        out=fetch_mustakbil(c,p,row,clean)
    elif provider=="brightspyre":
        from .scraper import fetch_brightspyre
        out=fetch_brightspyre(c,p,row,clean)
    elif provider=="jobzpk":
        from .scraper import fetch_jobzpk
        out=fetch_jobzpk(c,p,row,clean)
    elif provider=="remotive":
        from .scraper import fetch_remotive
        out=fetch_remotive(c,p,row,clean)
    elif provider=="weworkremotely":
        from .scraper import fetch_weworkremotely
        out=fetch_weworkremotely(c,p,row,clean)
    elif provider=="workingnomads":
        from .scraper import fetch_workingnomads
        out=fetch_workingnomads(c,p,row,clean)
    elif provider=="jsearch":
        from .jsearch import fetch_jsearch
        out=fetch_jsearch(c,p,http,row,safe_url,clean,skills)
    elif provider=="jooble":
        if not key: raise ValueError("API key not configured")
        data=http("https://jooble.org/api/"+quote(key,safe=""),data={"keywords":role or tag,"location":loc or "Remote","page":"1","ResultOnPage":70})
        out=[row(source,x.get("title"),x.get("company"),x.get("location"),x.get("link"),x.get("snippet"),employment=x.get("type"),posted=x.get("updated"),raw=x) for x in data.get("jobs",[])]
    elif provider=="adzuna":
        if not key or not opts.get("app_id"): raise ValueError("App ID and API key required")
        market=str(opts.get("market","gb")).lower()
        if not re.fullmatch("[a-z]{2}",market): raise ValueError("Invalid market")
        data=http(f"https://api.adzuna.com/v1/api/jobs/{market}/search/1",{"app_id":opts["app_id"],"app_key":key,"results_per_page":50,"what":role,"where":loc,"content-type":"application/json"})
        out=[row(source,x.get("title"),(x.get("company") or {}).get("display_name"),(x.get("location") or {}).get("display_name"),x.get("redirect_url"),x.get("description"),employment=x.get("contract_time"),posted=x.get("created"),raw=x) for x in data.get("results",[])]
    elif provider in ("greenhouse","lever"):
        boards=opts.get("boards",""); boards=boards.split(",") if isinstance(boards,str) else boards
        valid_boards=[str(b).strip() for b in list(boards or [])[:10] if re.fullmatch(r"[A-Za-z0-9_-]{1,100}",str(b).strip())]
        def _fetch_board(board):
            if provider=="greenhouse":
                data=http("https://boards-api.greenhouse.io/v1/boards/"+board+"/jobs",{"content":"true"},timeout=12)
                return [row(source,x.get("title"),board.title(),(x.get("location") or {}).get("name"),x.get("absolute_url"),x.get("content"),posted=x.get("updated_at"),raw=x) for x in data.get("jobs",[])[:100]]
            data=http("https://api.lever.co/v0/postings/"+board,{"mode":"json"},timeout=12)
            return [row(source,x.get("text"),board.title(),(x.get("categories") or {}).get("location"),x.get("hostedUrl"),x.get("descriptionPlain") or x.get("description"),x.get("workplaceType","").title(),(x.get("categories") or {}).get("commitment"),x.get("createdAt"),raw=x) for x in data[:100]]
        if valid_boards:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(6,len(valid_boards))) as pool:
                for fut in [pool.submit(_fetch_board,b) for b in valid_boards]:
                    try: out.extend(fut.result())
                    except Exception: continue
        if not out: raise ValueError("No board results; verify employer slugs")
    elif provider=="tavily":
        if not key: raise ValueError("API key not configured")
        clean_key=key.strip()
        domains=["pk.indeed.com","indeed.com","pk.linkedin.com","linkedin.com","rozee.pk","mustakbil.com","job-boards.greenhouse.io","boards.greenhouse.io","jobs.lever.co","jobs.ashbyhq.com","myworkdayjobs.com","wellfound.com","remoteok.com"]
        base_q=role or tag or "software engineer"
        queries=[
            f"{base_q} {loc or 'Pakistan'} open job vacancy careers apply",
            f"site:linkedin.com/posts {base_q} internship Pakistan open hiring apply",
            f"site:linkedin.com/posts {base_q} remote internship open hiring apply",
        ]
        if (loc or "").lower()!="remote":
            queries.append(f"{base_q} remote job hiring apply")
        seen_urls=set(); succeeded=0; last_err=None
        for q_text in queries:
            try:
                data=http("https://api.tavily.com/search",key=clean_key,data={"api_key":clean_key,"query":q_text,"search_depth":"basic","max_results":20,"time_range":"month","include_domains":domains},timeout=14)
                succeeded+=1
                for x in data.get("results",[]):
                    url=x.get("url",""); u=urlsplit(url)
                    if not url or url in seen_urls: continue
                    is_li_post=bool(re.search(r"linkedin\.com/(?:posts|feed/update)/",u.netloc+u.path,re.I))
                    if not is_li_post and not re.search(r"/(?:jobs?|postings|careers?|viewjob|rc/clk|positions?|openings?)/|jobs\.lever\.co/[^/]+/[^/]+|jobs\.ashbyhq\.com/[^/]+/[^/]+|indeed\.com/viewjob|linkedin\.com/jobs/view/",u.netloc+u.path,re.I): continue
                    seen_urls.add(url)
                    emp="Internship" if is_li_post and "intern" in f"{x.get('title','')} {x.get('content','')}".lower() else ""
                    out.append(row(source,x.get("title"),"LinkedIn Post" if is_li_post else "Unconfirmed",loc or "",url,x.get("content"),employment=emp,discovery=not is_li_post))
            except Exception as exc:
                last_err=exc
        if not succeeded and last_err: raise last_err
    return [x for x in out if x][:1000]
