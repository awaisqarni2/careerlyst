import unittest,io,json
from unittest.mock import patch
from careers.services.matching import match,fingerprint
from careers.services.providers import fetch,query_for,row
from careers.services.resumes import base_resume,pdf,draft,reference
import fitz
from PIL import Image
P={"name":"Sample Candidate","role":"Frontend Developer","skills":"React, TypeScript, Python","education":"Bachelor of Computer Science","experience":"Frontend Developer | Example Studio | 2024\nBuilt responsive interfaces with React.","projects":"Website built with React","preferred_location":"Pakistan","work_mode":"Remote"}
J={"title":"Frontend Developer","company":"Employer","description":"React, TypeScript, responsive interfaces, computer science","location":"Worldwide","mode":"Remote"}
class Tests(unittest.TestCase):
    def test_match_and_unrelated(self):
        s=match(J,P);self.assertGreater(s["score"],70);self.assertTrue(s["compatible"]);self.assertEqual(s["matched"],["react","typescript"])
        n=match({"title":"Accountant","description":"Tax accounting","mode":"On-site","location":"Germany"},P)
        self.assertFalse(n["compatible"]);self.assertFalse(n["related"]);self.assertLess(n["score"],s["score"])
    def test_provider_query_no_pii(self):
        tag,role,loc=query_for({**P,"email":"secret@example.com","phone":"+1234567"});self.assertIn("Frontend",tag);self.assertNotIn("secret",tag);self.assertEqual(loc,"Pakistan")
    def test_jobicy_normalization(self):
        with patch("careers.services.providers.http",return_value={"jobs":[{"jobTitle":"React Developer","companyName":"Acme","jobGeo":"Worldwide","url":"https://example.com/jobs/1","jobDescription":"React","jobType":["Full-time"]}]}):
            rows=fetch({"provider":"jobicy","label":"Jobicy","options":{}},P)
            self.assertEqual(rows[0]["mode"],"Remote");self.assertEqual(rows[0]["source"],"Jobicy")
        self.assertIsNone(row("Source","Test","Company","Remote","javascript:invalid"))
    def test_role_alias_and_location(self):
        j={"title":"Front-end Engineer","description":"React", "location":"Worldwide","mode":"Remote"}
        self.assertTrue(match(j,P)["related"])
        self.assertTrue(match(j,P)["compatible"])
        self.assertFalse(match({**j,"location":"United States"},P)["compatible"])
    def test_jobicy_bounded_search(self):
        with patch("careers.services.providers.http",return_value={"jobs":[]}) as call:
            fetch({"provider":"jobicy","label":"Jobicy","options":{}},{**P,"role":"Frontend Developer "*8})
            self.assertEqual(call.call_count,2)
            self.assertLessEqual(len(call.call_args.args[1]["tag"]),50)
    def test_dedupe(self):
        self.assertEqual(fingerprint("Developer","Acme","Remote","https://a.com/1"),fingerprint("developer","ACME","remote","https://b.com/2"))
    def test_pdf_templates_and_pagination(self):
        for t in ("executive","editorial","classic"):
            r=base_resume(P,J,t);self.assertEqual(r["template"],t)
            with fitz.open(stream=pdf(r),filetype="pdf") as doc:
                self.assertEqual(len(doc),1);self.assertIn("Sample Candidate",doc[0].get_text());self.assertIn("React".lower(),doc[0].get_text().lower())
        r["sections"]["experience"]="\n".join(f"Approved experience statement {i}" for i in range(120))
        with fitz.open(stream=pdf(r),filetype="pdf") as doc:
            self.assertGreater(len(doc),1);self.assertIn("119","".join(page.get_text() for page in doc))
    def test_reference_image_and_pdf(self):
        class Upload(io.BytesIO):
            @property
            def size(self):return len(self.getvalue())
        b=io.BytesIO();Image.new("RGB",(200,200),"teal").save(b,"PNG")
        self.assertTrue(reference(Upload(b.getvalue()))[1][0].startswith("data:image/jpeg"))
        text,images=reference(Upload(pdf(base_resume(P,J))))
        self.assertIn("Sample Candidate",text);self.assertEqual(len(images),1)
    def test_ai_rewrite_safety_and_fallback(self):
        r=base_resume(P,J)
        reply={"choices":[{"message":{"content":json.dumps({"template":"editorial","accent":"#8C4451","sections":{"skills":"React, invented tool","experience":"Improved sales by 99%","summary":"Frontend developer focused on React."}})}}]}
        with patch("careers.services.resumes.http",return_value=reply) as call:
            output=draft(P,J,r,"Change style","",[],[{"provider":"openai","key":"fake-key","model":"mock","vision":True,"label":"Mock"}])
            self.assertEqual(output["template"],"editorial")
            self.assertNotIn("invented",output["sections"]["skills"])
            self.assertEqual(output["sections"]["experience"],r["sections"]["experience"])
            self.assertNotIn(P["name"],str(call.call_args))
if __name__=="__main__":unittest.main()

class UpgradeTests(unittest.TestCase):
    def test_cv_import_local(self):
        from careers.services.cv_import import parse_text
        p=parse_text("Aisha Khan\nFrontend Developer\naisha@example.com\nSkills\nReact, JavaScript\nEducation\nBS Computer Science")
        self.assertEqual(p["name"],"Aisha Khan");self.assertEqual(p["role"],"Frontend Developer")
        self.assertEqual(p["skills"],"React, JavaScript");self.assertEqual(p["education"],"BS Computer Science")
    def test_deadline_date_only_end_of_day(self):
        from careers.services.lifecycle import deadline,extract_deadline,is_job_closed
        self.assertEqual(deadline("2026-12-31").hour,23)
        self.assertIsNone(deadline("unknown"))
        self.assertEqual(extract_deadline("Last date to apply: 31 Dec 2026").date().isoformat(),"2026-12-31")
        self.assertEqual(extract_deadline("Application deadline: December 25, 2026").date().isoformat(),"2026-12-25")
        self.assertEqual(extract_deadline("Closing date: 15/01/2027").date().isoformat(),"2027-01-15")
        self.assertIsNone(extract_deadline("We are hiring a developer with 5 years experience."))
        self.assertTrue(is_job_closed(description="This position has been filled."))
        self.assertTrue(is_job_closed(description="No longer accepting applications for this role."))
        self.assertTrue(is_job_closed(title="[Closed] Frontend Developer"))
        self.assertTrue(is_job_closed(raw={"status":"closed"}))
        self.assertTrue(is_job_closed(raw={"is_active":False}))
        self.assertFalse(is_job_closed(title="Frontend Developer",description="Open role, apply now."))
    def test_jsearch_real_links_only(self):
        from careers.services.jsearch import publisher
        self.assertEqual(publisher("https://www.linkedin.com/jobs/view/123"),"LinkedIn")
        self.assertEqual(publisher("https://pk.indeed.com/viewjob?jk=abc"),"Indeed")
        self.assertEqual(publisher("https://linkedin.com.evil.example/jobs/view/123"),"")
        data={"status":"OK","data":{"jobs":[{"job_id":"1","job_title":"Frontend Developer","employer_name":"Test Employer","job_location":"Pakistan","job_description":"React","job_apply_link":"https://example.com/jobs/123","apply_options":[{"publisher":"LinkedIn","apply_link":"https://www.linkedin.com/jobs/view/123"},{"publisher":"Indeed","apply_link":"https://pk.indeed.com/viewjob?jk=abc"},{"publisher":"Employer","apply_link":"https://example.com/jobs/123","is_direct":True}]}]}}
        with patch("careers.services.providers.http",return_value=data) as m:
            rows=fetch({"provider":"jsearch","label":"JSearch","key":"mock","options":{"country":"pk","pages":2}},P)
            self.assertEqual(len(rows),1);self.assertIn("LinkedIn",rows[0]["sources"]);self.assertIn("Indeed",rows[0]["sources"])
            self.assertEqual(rows[0]["metadata"]["applyUrl"],"https://example.com/jobs/123");self.assertEqual(m.call_count,3)
    def test_himalayas_and_remoteok_adapters(self):
        h_page1={"jobs":[{"title":"Senior React Engineer","companyName":"Himalayas Co","locationRestrictions":["United States","Canada"],"applicationLink":"https://himalayas.app/jobs/1","guid":"https://himalayas.app/jobs/1","description":"<p>React & TypeScript</p>","employmentType":"Full Time","pubDate":1797685204,"expiryDate":1802499649,"minSalary":120000,"maxSalary":160000,"currency":"USD","salaryPeriod":"annual","seniority":["Senior"],"categories":["Engineering"],"parentCategories":["Software Engineering"]}],"nextCursor":"abc123"}
        h_page2={"jobs":[{"title":"Backend Python Dev","companyName":"Cloud Labs","locationRestrictions":[],"applicationLink":"https://himalayas.app/jobs/2","guid":"https://himalayas.app/jobs/2","excerpt":"Python APIs","employmentType":"Contract","pubDate":1797685000}]}
        with patch("careers.services.providers.http",side_effect=[h_page1,h_page2]) as call:
            rows=fetch({"provider":"himalayas","label":"Himalayas","key":"opt-key","options":{"pages":3}},P)
            self.assertEqual(len(rows),2);self.assertEqual(call.call_count,2)
            self.assertEqual(call.call_args_list[0].kwargs["key"],"opt-key")
            self.assertEqual(rows[0]["source"],"Himalayas");self.assertEqual(rows[0]["mode"],"Remote")
            self.assertEqual(rows[0]["location"],"United States, Canada")
            self.assertIn("120000",rows[0]["metadata"]["salary"]);self.assertEqual(rows[0]["metadata"]["level"],"Senior")
            self.assertEqual(rows[0]["metadata"]["applyUrl"],"https://himalayas.app/jobs/1")
            self.assertEqual(rows[1]["location"],"Worldwide")
        r_data=[{"legal":"Terms notice"},{"position":"Frontend Engineer","company":"RemoteCo","location":"","url":"https://remoteok.com/remote-jobs/1","apply_url":"https://remoteok.com/l/1","description":"<p>Build UI</p>","date":"2026-12-18T13:20:08+00:00","tags":["react","frontend"],"salary_min":90000,"salary_max":130000}]
        with patch("careers.services.providers.http",return_value=r_data):
            rows=fetch({"provider":"remoteok","label":"Remote OK","options":{}},P)
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]["title"],"Frontend Engineer")
            self.assertEqual(rows[0]["source"],"Remote OK");self.assertEqual(rows[0]["mode"],"Remote")
            self.assertEqual(rows[0]["location"],"Worldwide");self.assertEqual(rows[0]["metadata"]["tags"],["react","frontend"])
            self.assertIn("90000",rows[0]["metadata"]["salary"])
    def test_builtin_scrapers_linkedin_mustakbil_brightspyre(self):
        li_html='''<li><div class="base-card" data-entity-urn="urn:li:jobPosting:123456"><a class="base-card__full-link" href="https://pk.linkedin.com/jobs/view/python-dev-123456?position=1"></a><h3 class="base-search-card__title">Python Engineer</h3><h4 class="base-search-card__subtitle">Lahore Tech</h4><span class="job-search-card__location">Lahore, Punjab, Pakistan</span><time datetime="2026-12-18"></time></div></li>'''
        li_detail='''<div class="show-more-less-html__markup"><p>Build Django APIs</p></div><li class="description__job-criteria-item"><h3>Employment type</h3><span>Full-time</span></li>'''
        with patch("careers.services.scraper._fetch_html",side_effect=lambda url,params=None,timeout=10: li_detail if "jobPosting/" in url else li_html):
            rows=fetch({"provider":"linkedin","label":"LinkedIn","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["title"],"Python Engineer")
            self.assertEqual(rows[0]["company"],"Lahore Tech")
            self.assertEqual(rows[0]["url"],"https://pk.linkedin.com/jobs/view/python-dev-123456")
            self.assertEqual(rows[0]["metadata"]["providerCountry"],"pk")
            self.assertIn("Django APIs",rows[0]["description"])
        m_html='''<article class="jc-card"><a class="jc-title__link" href="/jobs/job/999">React Developer</a><span class="jc-byline__name">Karachi Labs</span><span class="jc-byline__place">Karachi</span><span class="jc-pill--remote">Remote</span><span class="jc-fact">Full-time</span><time datetime="2026-12-19"></time></article>'''
        with patch("careers.services.scraper._fetch_html",return_value=m_html):
            rows=fetch({"provider":"mustakbil","label":"Mustakbil (Pakistan)","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["company"],"Karachi Labs")
            self.assertEqual(rows[0]["mode"],"Remote")
            self.assertEqual(rows[0]["metadata"]["providerCountry"],"pk")
        b_html='''<div typeof="JobPosting"><span property="name">Islamabad Org</span><a class="title-job" href="/jobs/abc">Data Analyst</a><span property="addressLocality">Islamabad</span><span property="employmentType">Full-time</span><span property="datePosted">2026-12-10</span><span property="validThrough">2026-12-30</span></div>'''
        with patch("careers.services.scraper._fetch_html",return_value=b_html):
            rows=fetch({"provider":"brightspyre","label":"BrightSpyre (Pakistan)","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["title"],"Data Analyst")
            self.assertEqual(rows[0]["location"],"Islamabad, Pakistan")
            self.assertEqual(rows[0]["metadata"]["providerCountry"],"pk")
    def test_new_pakistan_and_remote_scrapers(self):
        jz_html='''<div class="row_container"><div class="cell1"><a href="https://www.jobz.pk/software-engineer-intern_jobs-12345.html">Software Engineer Intern</a></div><div class="cell2"><a href="#">Lahore Soft</a></div><div class="cell_three"><div class="inner_cell">Lahore</div><div class="inner_cell">19-Dec-2026</div></div></div>'''
        with patch("careers.services.scraper._fetch_html",return_value=jz_html):
            rows=fetch({"provider":"jobzpk","label":"Jobz.pk (Pakistan)","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["company"],"Lahore Soft")
            self.assertEqual(rows[0]["location"],"Lahore, Pakistan")
            self.assertEqual(rows[0]["employment"],"Internship")
            self.assertEqual(rows[0]["metadata"]["providerCountry"],"pk")
        rem_json={"jobs":[{"title":"React Developer","company_name":"GlobalTech","candidate_required_location":"Worldwide","url":"https://remotive.com/remote-jobs/software/react-1","description":"<p>React & TypeScript</p>","job_type":"full_time","publication_date":"2026-12-19T10:00:00","salary":"$80k-$100k","tags":["react"]}]}
        with patch("careers.services.scraper._fetch_json",return_value=rem_json):
            rows=fetch({"provider":"remotive","label":"Remotive","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["mode"],"Remote")
            self.assertEqual(rows[0]["employment"],"Full-time")
            self.assertEqual(rows[0]["metadata"]["provider"],"remotive")
        wwr_xml='''<rss version="2.0"><channel><item><title>Acme Remote: Frontend Engineer</title><link>https://weworkremotely.com/remote-jobs/acme-fe</link><region>Anywhere in the World</region><type>Full-Time</type><skills>React, TypeScript</skills><pubDate>Sat, 19 Dec 2026 01:17:40 +0000</pubDate><description>Build modern web apps</description></item></channel></rss>'''
        with patch("careers.services.scraper._fetch_xml",return_value=wwr_xml):
            rows=fetch({"provider":"weworkremotely","label":"We Work Remotely","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["company"],"Acme Remote")
            self.assertEqual(rows[0]["title"],"Frontend Engineer")
            self.assertEqual(rows[0]["location"],"Worldwide")
            self.assertEqual(rows[0]["mode"],"Remote")
        wn_json=[{"title":"Python Backend Intern","company_name":"NomadLabs","location":"Worldwide","url":"https://www.workingnomads.com/job/go/999/","description":"Django APIs","tags":"python,django","category_name":"Development","pub_date":"2026-12-18T12:00:00Z"}]
        with patch("careers.services.scraper._fetch_json",return_value=wn_json):
            rows=fetch({"provider":"workingnomads","label":"Working Nomads","options":{}},P)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["employment"],"Internship")
            self.assertEqual(rows[0]["mode"],"Remote")
