from django.db import models
from django.conf import settings
class Profile(models.Model):
    user=models.OneToOneField(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name="career_profile")
    data=models.JSONField(default=dict)
    updated_at=models.DateTimeField(auto_now=True)
class Job(models.Model):
    fingerprint=models.CharField(max_length=64,unique=True)
    title=models.CharField(max_length=220)
    company=models.CharField(max_length=220)
    location=models.CharField(max_length=220,blank=True)
    url=models.URLField(max_length=1000)
    description=models.TextField(blank=True)
    source=models.CharField(max_length=80)
    sources=models.JSONField(default=list)
    mode=models.CharField(max_length=30,blank=True)
    employment=models.CharField(max_length=80,blank=True)
    posted=models.DateTimeField(null=True,blank=True)
    last_seen=models.DateTimeField(db_index=True)
    discovery=models.BooleanField(default=False)
    expires_at=models.DateTimeField(null=True,blank=True,db_index=True)
    is_active=models.BooleanField(default=True,db_index=True)
    metadata=models.JSONField(default=dict,blank=True)
    class Meta: ordering=["-last_seen"]
class SavedJob(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    job=models.ForeignKey(Job,on_delete=models.CASCADE)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta: constraints=[models.UniqueConstraint(fields=["user","job"],name="one_save_per_user_job")]
class Resume(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    job=models.ForeignKey(Job,null=True,blank=True,on_delete=models.SET_NULL)
    data=models.JSONField(default=dict)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
class FeedCache(models.Model):
    key=models.CharField(max_length=64,unique=True)
    source=models.CharField(max_length=80)
    rows=models.JSONField(default=list)
    fetched_at=models.DateTimeField()
class SearchRun(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    statuses=models.JSONField(default=list)
    created_at=models.DateTimeField(auto_now_add=True)
class Integration(models.Model):
    PROVIDERS=[(x,{"remoteok":"Remote OK","linkedin":"LinkedIn","linkedin_posts":"LinkedIn Posts (Internships)","mustakbil":"Mustakbil (Pakistan)","brightspyre":"BrightSpyre (Pakistan)","jobzpk":"Jobz.pk (Pakistan)","remotive":"Remotive","weworkremotely":"We Work Remotely","workingnomads":"Working Nomads"}.get(x,x.title())) for x in ("openai","groq","gemini","linkedin","linkedin_posts","mustakbil","brightspyre","jobzpk","remotive","weworkremotely","workingnomads","tavily","jooble","adzuna","greenhouse","lever","jobicy","arbeitnow","himalayas","remoteok","jsearch")]
    provider=models.CharField(max_length=30,choices=PROVIDERS)
    label=models.CharField(max_length=100)
    model_name=models.CharField(max_length=150,blank=True,help_text="AI model ID; leave blank for job providers")
    encrypted_key=models.TextField(blank=True,editable=False)
    options=models.JSONField(default=dict,blank=True,help_text="Non-secret settings: market, boards, Adzuna app_id, etc.")
    enabled=models.BooleanField(default=True)
    vision=models.BooleanField(default=False)
    priority=models.PositiveIntegerField(default=10)
    class Meta: ordering=["priority","id"]
    def __str__(self): return self.label
class AIUsage(models.Model):
    user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE)
    created_at=models.DateTimeField(auto_now_add=True,db_index=True)
class SiteSettings(models.Model):
    hide_source_data=models.BooleanField(default=False,help_text="Hide connected job feed websites and source names across the application.")
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        verbose_name="Site settings"
        verbose_name_plural="Site settings"
    def __str__(self): return "Site settings"
    def save(self,*args,**kwargs):
        super().save(*args,**kwargs)
        from django.core.cache import cache
        cache.set("site-settings-hide-sources-v1",bool(self.hide_source_data),60)
    @classmethod
    def load(cls):
        obj,_=cls.objects.get_or_create(pk=1)
        return obj
