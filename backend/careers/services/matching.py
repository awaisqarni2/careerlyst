"""Explainable matching; no invented qualifications or hiring probability."""
import re, hashlib, html
from functools import lru_cache
from urllib.parse import urlsplit, urlunsplit
STOP={"the","and","with","for","senior","junior","entry","level","of","a","an","in"}
ALIASES={"js":"javascript","nodejs":"node.js","reactjs":"react","react.js":"react","postgres":"postgresql","powerbi":"power bi","ml":"machine learning","ui/ux":"ux design"}
VOCAB=["javascript","typescript","react","next.js","node.js","python","django","flask","fastapi","java","spring","c++","c#","sql","postgresql","mysql","mongodb","redis","docker","kubernetes","aws","azure","git","html","css","tailwind","figma","adobe photoshop","illustrator","excel","power bi","tableau","pandas","numpy","machine learning","seo","digital marketing","project management","accounting","customer support","salesforce","communication","rest api","graphql","linux","terraform","testing","data analysis"]
GENERIC_SKILLS={"communication","teamwork","leadership","problem solving","time management","microsoft office"}
EXP_STOP={'worked','work','using','experience','years','company','project','developed','built'}
EDU_STOP={'degree','university','college','bachelor','master','school','year','science'}

_HTML_RE=re.compile(r"<[^>]*>")
_WS_RE=re.compile(r"\s+")
_SPLIT_RE=re.compile(r"[,;\n·]+")
_TOKEN_RE=re.compile(r"[a-z0-9+#]+")
_FRONTEND_RE=re.compile(r"\bfront[- ]?end\b")
_BACKEND_RE=re.compile(r"\bback[- ]?end\b")
_FULLSTACK_RE=re.compile(r"\bfull[- ]?stack\b")
_DEV_RE=re.compile(r"\b(developer|programmer|engineer)\b")

_ALIAS_BY_TERM={}
for _k,_v in ALIASES.items():
    _ALIAS_BY_TERM.setdefault(_v,[]).append(_k)

_VOCAB_TERMS=list(dict.fromkeys([*VOCAB,*ALIASES.keys()]))
_VOCAB_TERMS.sort(key=len,reverse=True)
_VOCAB_RE=re.compile(r"(?<![\w+#])(?:"+"|".join(re.escape(t) for t in _VOCAB_TERMS)+r")(?![\w+#])")

@lru_cache(maxsize=512)
def _term_pattern(term):
    parts=[r"(?<![\w+#])"+re.escape(term)+r"(?![\w+#])"]
    for alias in _ALIAS_BY_TERM.get(term,()):
        parts.append(r"(?<!\w)"+re.escape(alias)+r"(?!\w)")
    return re.compile("|".join(parts),re.I)

def clean(t):
    s=str(t or "")
    if "<" in s: s=_HTML_RE.sub(" ",s)
    if "&" in s: s=html.unescape(s)
    return _WS_RE.sub(" ",s).strip()
def normalize(t): return clean(t).lower()
def skills(text):
    if isinstance(text,list): items=text
    else: items=_SPLIT_RE.split(str(text or ""))
    return list(dict.fromkeys(ALIASES.get(normalize(x),normalize(x)) for x in items if normalize(x)))
def mentions(term,text):
    return bool(_term_pattern(term.lower()).search(text))
def _tokens_norm(s): return set(_TOKEN_RE.findall(s))-STOP
def tokens(t): return _tokens_norm(normalize(t))
_ROLE_ALIAS_RE=re.compile(r"\b(?:front[- ]?end|back[- ]?end|full[- ]?stack|developer|programmer|engineer)\b")
_ROLE_ALIAS_MAP={"developer":"developer","programmer":"developer","engineer":"developer"}

def _role_repl(m):
    w=m.group(0)
    if w in _ROLE_ALIAS_MAP: return "developer"
    if w.startswith("front"): return "frontend"
    if w.startswith("back"): return "backend"
    return "fullstack"

def _role_tokens_norm(s):
    if not s: return set()
    return _tokens_norm(_ROLE_ALIAS_RE.sub(_role_repl,s))
def role_tokens(t): return _role_tokens_norm(normalize(t))
def fingerprint(title,company,location,url):
    return hashlib.sha256(("|".join(map(normalize,(title,company,location))) if company!="Unconfirmed" else canonical_url(url)).encode()).hexdigest()
def canonical_url(url):
    u=urlsplit(str(url)); return urlunsplit((u.scheme,u.netloc.lower(),u.path.rstrip("/"),u.query,""))

def _detect_vocab(norm_text):
    found=set()
    for m in _VOCAB_RE.finditer(norm_text):
        tok=m.group(0)
        found.add(ALIASES.get(tok,tok))
    return found

@lru_cache(maxsize=4096)
def _job_features(raw_title,raw_desc):
    title_text=normalize(raw_title)
    s=str(raw_desc or "")
    if "<" in s: s=_HTML_RE.sub(" ",s)
    if "&" in s: s=html.unescape(s)
    desc=s.lower()
    title_toks=_role_tokens_norm(title_text)
    desc_role_toks=_role_tokens_norm(desc)
    desc_toks=_tokens_norm(desc)
    detected_desc_set=_detect_vocab(desc)
    detected_all_set=detected_desc_set|_detect_vocab(title_text)
    detected=tuple(s for s in VOCAB if s in detected_desc_set)
    return title_text,title_toks,desc,desc_role_toks,desc_toks,detected_desc_set,detected_all_set,detected

def compile_profile(p):
    if not p: return None
    cand=skills(p.get("skills"))
    cand_set=set(cand)
    vocab_set=set(VOCAB)
    return {
        "role":role_tokens(p.get("role")),
        "candidate":cand,
        "candidate_set":cand_set,
        "candidate_custom":[s for s in cand if s not in vocab_set],
        "interests":tokens(p.get("interests")),
        "want":normalize(p.get("work_mode")),
        "desired":normalize(p.get("preferred_location")),
        "employment":normalize(p.get("employment")).replace("-"," "),
        "seniority":normalize(p.get("seniority")),
        "experience_words":tokens(p.get("experience"))-EXP_STOP,
        "edu_words":tokens(p.get("education"))-EDU_STOP,
    }

def match(job,p,compiled=None):
    cp=compiled or compile_profile(p)
    role=cp["role"]; candidate=cp["candidate"]; candidate_set=cp["candidate_set"]
    title_text,title,desc,desc_role_toks,desc_toks,detected_desc_set,detected_all_set,detected=_job_features(job.get("title") or "",job.get("description") or "")
    if cp["candidate_custom"]:
        combined=title_text+" "+desc
        custom_hits={s for s in cp["candidate_custom"] if _term_pattern(s).search(combined)}
    else:
        custom_hits=set()
    relevant=[s for s in candidate if s in detected_all_set or s in custom_hits]
    specific=[s for s in relevant if s not in GENERIC_SKILLS]
    gaps=[s for s in detected if s not in candidate_set][:12]
    role_len=max(1,len(role))
    role_fit=len(role & title)/role_len; desc_fit=len(role & desc_role_toks)/role_len
    interests=cp["interests"]; interest_fit=bool(interests & title)
    skill_fit=min(1,len(relevant)/max(1,min(5,len(detected_desc_set|set(relevant)))))
    mode=normalize(job.get("mode")); want=cp["want"]; loc=normalize(job.get("location")); desired=cp["desired"]
    remote_global=mode=="remote" and any(x in loc for x in ("worldwide","anywhere","global"))
    desired_parts=[part.strip() for part in desired.split(",") if len(part.strip())>=2]
    location_ok=not desired or not loc or desired in loc or loc in desired or any(part in loc for part in desired_parts) or remote_global or loc=="remote"
    mode_ok=not want or not mode or want==mode
    employment=cp["employment"]; jt=normalize(job.get("employment")).replace("-"," "); type_ok=not employment or not jt or employment in jt
    seniority=cp["seniority"]
    exp_fit=.5
    if seniority:
        level="senior" if any(x in title_text for x in ("senior","staff","principal","lead")) else "entry" if any(x in title_text for x in ("junior","intern","graduate","entry")) else ""
        exp_fit=1 if (level==seniority or (level=="entry" and seniority=="junior")) else 0 if level else .5
    experience_words=cp["experience_words"]
    edu_words=cp["edu_words"]
    if experience_words or edu_words:
        evidence=desc_toks|title
        history_fit=min(1,len(experience_words&evidence)/4) if experience_words else 0
        edu_fit=min(1,len(edu_words&evidence)/3) if edu_words else 0
    else:
        history_fit=0; edu_fit=0
    score=round(40*max(role_fit,.45*desc_fit,.25*interest_fit)+36*skill_fit+8*exp_fit+6*(location_ok and mode_ok and type_ok)+6*history_fit+4*edu_fit)
    related=bool(specific or (role_fit>=.5 and bool((role & title)-{"developer","manager","specialist","assistant"})) or (role==title and role) or interest_fit)
    reasons=[]
    if relevant: reasons.append(f"{len(relevant)} confirmed skills mentioned")
    if role_fit>=.5: reasons.append("Target role aligns")
    if history_fit>=.5: reasons.append("Relevant experience keywords")
    if edu_fit>=.5: reasons.append("Related education keywords")
    if not location_ok: reasons.append("Location eligibility differs")
    elif mode=="remote" and not remote_global: reasons.append("Check remote country eligibility")
    if not mode_ok: reasons.append("Different work mode")
    if not type_ok: reasons.append("Different employment type")
    return {"score":score,"matched":relevant,"gaps":gaps,"compatible":bool(location_ok and mode_ok and type_ok),"related":related,"reasons":reasons or ["Limited evidence of fit"]}
