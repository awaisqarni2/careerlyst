import os,base64,hashlib
from cryptography.fernet import Fernet
from django.conf import settings
from careers.models import Integration
def cipher():
    secret=os.getenv("INTEGRATION_ENCRYPTION_SECRET") or settings.SECRET_KEY
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
def encrypt(key): return cipher().encrypt(key.encode()).decode() if key else ""
def decrypt(value): return cipher().decrypt(value.encode()).decode() if value else ""
PUBLIC_JOB_PROVIDERS=("linkedin","linkedin_posts","mustakbil","brightspyre","jobzpk","remotive","weworkremotely","workingnomads","jobicy","arbeitnow","himalayas","remoteok","greenhouse")
DEFAULT_PROVIDER_OPTIONS={
    "jobicy":{"industries":["dev","data-science","design-multimedia","marketing","business","supporting"]},
    "arbeitnow":{"pages":2},
    "himalayas":{"pages":3},
    "greenhouse":{"boards":"gitlab,cloudflare,datadog,figma,stripe,airbnb"},
}
LABELS={"remoteok":"Remote OK","linkedin":"LinkedIn","linkedin_posts":"LinkedIn Posts (Internships)","mustakbil":"Mustakbil (Pakistan)","brightspyre":"BrightSpyre (Pakistan)","jobzpk":"Jobz.pk (Pakistan)","remotive":"Remotive","weworkremotely":"We Work Remotely","workingnomads":"Working Nomads","greenhouse":"Greenhouse"}
DEFAULTS={
"openai":("gpt-4.1-mini",True),"groq":("openai/gpt-oss-120b",False),"gemini":("gemini-2.5-flash",True),
"linkedin":("",False),"linkedin_posts":("",False),"mustakbil":("",False),"brightspyre":("",False),"jobzpk":("",False),"remotive":("",False),"weworkremotely":("",False),"workingnomads":("",False),"jsearch":("",False),"jobicy":("",False),"arbeitnow":("",False),"himalayas":("",False),"remoteok":("",False),"greenhouse":("",False),"tavily":("",False),"jooble":("",False),"adzuna":("",False),"lever":("",False)}
def _merged_options(provider,raw_opts):
    base=dict(DEFAULT_PROVIDER_OPTIONS.get(provider,{}))
    if isinstance(raw_opts,dict):
        for k,v in raw_opts.items():
            if v not in ("",None,[]):
                base[k]=v
    if provider=="greenhouse" and not base.get("boards"):
        base["boards"]=os.getenv("GREENHOUSE_BOARDS","") or DEFAULT_PROVIDER_OPTIONS["greenhouse"]["boards"]
    if provider=="lever" and not base.get("boards"):
        base["boards"]=os.getenv("LEVER_BOARDS","")
    return base
def is_job_provider_configured(c):
    provider=c.get("provider","")
    opts=c.get("options") or {}
    key=str(c.get("key") or "").strip()
    if provider=="adzuna":
        return bool(key and str(opts.get("app_id") or "").strip())
    if provider in ("greenhouse","lever"):
        boards=opts.get("boards")
        if isinstance(boards,str):
            return bool(boards.strip())
        return bool(boards)
    if provider in PUBLIC_JOB_PROVIDERS:
        return True
    return bool(key)
def configs():
    records=list(Integration.objects.all()); configured={x.provider for x in records}; result=[]
    for x in records:
        if not x.enabled: continue
        try: key=decrypt(x.encrypted_key)
        except Exception: key=""
        if not key: key=os.getenv(x.provider.upper()+"_API_KEY","").strip()
        result.append({"provider":x.provider,"label":x.label,"model":x.model_name,"key":key,"vision":x.vision,"priority":x.priority,"options":_merged_options(x.provider,x.options)})
    for i,(provider,(default_model,vision)) in enumerate(DEFAULTS.items()):
        if provider in configured: continue
        key=os.getenv(provider.upper()+"_API_KEY","")
        opts=_merged_options(provider,{})
        if provider=="adzuna": opts={"app_id":os.getenv("ADZUNA_APP_ID",""),"market":os.getenv("ADZUNA_MARKET","gb")}
        if provider in PUBLIC_JOB_PROVIDERS or key or opts.get("boards"):
            result.append({"provider":provider,"key":key,"model":os.getenv(provider.upper()+"_MODEL",default_model),"vision":vision,"priority":100+i,"label":LABELS.get(provider,provider.title()),"options":opts})
    return sorted(result,key=lambda x:x["priority"])
