import concurrent.futures,hashlib,json,logging,threading
from urllib.error import HTTPError
logger=logging.getLogger(__name__)
PERSIST_LOCK=threading.Lock()
from datetime import datetime,timedelta,timezone as tz
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.db import transaction
from .providers import fetch,query_for
from .lifecycle import deadline,extract_deadline,is_job_closed
from .integrations import configs,PUBLIC_JOB_PROVIDERS
from careers.models import FeedCache,Job,SearchRun
def parse_date(value):
    try:
        if str(value).isdigit():
            v=int(value); return datetime.fromtimestamp(v/1000 if v>1e11 else v,tz=tz.utc)
        d=parse_datetime(value)
        return timezone.make_aware(d,tz.utc) if d and timezone.is_naive(d) else d
    except (TypeError,ValueError,OverflowError): return None
def refresh(user,profile,public=False):
    now=timezone.now(); sources=[c for c in configs() if c["provider"] not in ("openai","groq","gemini")]; jobs=[]; statuses=[]; pending={}
    if public: sources=[c for c in sources if c["provider"] in PUBLIC_JOB_PROVIDERS]
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=min(16,max(4,len(sources))))
    try:
        for c in sources[:24]:
            query=query_for(profile) if c["provider"] not in ("arbeitnow","himalayas","remoteok","greenhouse","lever","mustakbil","jobzpk","weworkremotely","workingnomads") else ()
            k=hashlib.sha256(json.dumps(["metadata-v6",c["provider"],c["label"],query,c["options"]],sort_keys=True).encode()).hexdigest()
            cache=FeedCache.objects.filter(key=k).first()
            if cache and now-cache.fetched_at<timedelta(hours=1):
                jobs.extend((r,cache.fetched_at) for r in cache.rows); statuses.append({"source":c["label"],"status":"cached","count":len(cache.rows),"time":cache.fetched_at.isoformat()})
            else: pending[pool.submit(fetch,c,profile)]=(c,k,cache)
        done,unfinished=concurrent.futures.wait(pending,timeout=55)
        for f,(c,k,cache) in pending.items():
            try:
                if f not in done: raise TimeoutError()
                rows=f.result(); fetched=timezone.now()
                with PERSIST_LOCK:
                    FeedCache.objects.update_or_create(key=k,defaults={"source":c["label"],"rows":rows,"fetched_at":fetched})
                jobs.extend((r,fetched) for r in rows); statuses.append({"source":c["label"],"status":"live","count":len(rows),"time":fetched.isoformat()})
            except Exception as exc:
                logger.warning("Job source %s failed: %s", c["label"], exc)
                if isinstance(exc,TimeoutError): reason="Request timed out"
                elif isinstance(exc,HTTPError) and exc.code in (401,403): reason="Invalid or unauthorized API key"
                elif isinstance(exc,HTTPError) and exc.code in (402,429,432): reason="API usage limit exceeded"
                elif isinstance(exc,HTTPError): reason=f"HTTP {exc.code}"
                else: reason="Temporarily unreachable"
                if cache: jobs.extend((r,cache.fetched_at) for r in cache.rows)
                statuses.append({"source":c["label"],"status":"unavailable","reason":reason,"count":len(cache.rows) if cache else 0,"time":cache.fetched_at.isoformat() if cache else None})
    finally: pool.shutdown(wait=False,cancel_futures=True)
    # Persist in fast bulk-lookup batches for SQLite & Postgres speed and lock safety
    batch_size=200
    for start in range(0,len(jobs),batch_size):
        chunk=jobs[start:start+batch_size]
        prepared=[]
        seen_urls=set(); seen_fps=set()
        for r,seen in chunk:
            r=dict(r); pk=r.pop("fingerprint"); r["posted"]=parse_date(r["posted"]); r["last_seen"]=seen
            r["metadata"]=dict(r.get("metadata") or {})
            raw_closed=bool(r["metadata"].pop("closed",False))
            r["expires_at"]=deadline(r["metadata"].get("expires")) or extract_deadline(r.get("description",""))
            if r["expires_at"] and not r["metadata"].get("expires"): r["metadata"]["expires"]=r["expires_at"].date().isoformat()
            closed=raw_closed or is_job_closed(r.get("title",""),r.get("description",""))
            r["is_active"]=(not closed) and (not r["expires_at"] or r["expires_at"]>now)
            prepared.append((pk,r,seen,closed))
            seen_urls.add(r["url"]); seen_fps.add(pk)
        with PERSIST_LOCK, transaction.atomic():
            by_url={j.url:j for j in Job.objects.filter(url__in=seen_urls)}
            by_fp={j.fingerprint:j for j in Job.objects.filter(fingerprint__in=seen_fps)}
            to_create=[]
            for pk,r,seen,closed in prepared:
                obj=by_url.get(r["url"]) or by_fp.get(pk)
                if obj is None:
                    new_obj=Job(fingerprint=pk,**r)
                    to_create.append(new_obj)
                    by_url[r["url"]]=new_obj
                    by_fp[pk]=new_obj
                else:
                    # Keep structured listings ahead of unverified discoveries and don't freshen stale cache.
                    obj.sources=list(dict.fromkeys(obj.sources+r["sources"]))
                    if closed:
                        obj.is_active=False
                    elif (seen>obj.last_seen or (seen==obj.last_seen and obj.is_active)) and (not r["discovery"] or obj.discovery):
                        prior=obj.metadata.copy()
                        if not r["expires_at"]: r["expires_at"]=obj.expires_at
                        r["is_active"]=not r["expires_at"] or r["expires_at"]>now
                        links=prior.get("applyOptions",[])+r["metadata"].get("applyOptions",[])
                        r["metadata"]={**prior,**{k:v for k,v in r["metadata"].items() if v not in ("",None,[])}}
                        if links: r["metadata"]["applyOptions"]=list({a["url"]:a for a in links if isinstance(a,dict) and a.get("url")}.values())
                        for k,v in r.items():
                            if k!="sources": setattr(obj,k,v)
                    if obj.pk:
                        obj.save()
            if to_create:
                Job.objects.bulk_create(to_create,ignore_conflicts=True)
    if user is not None: SearchRun.objects.create(user=user,statuses=statuses)
    return statuses
