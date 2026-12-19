from django.core.management.base import BaseCommand
from careers.models import Integration
from careers.services.integrations import DEFAULTS,DEFAULT_PROVIDER_OPTIONS,LABELS,PUBLIC_JOB_PROVIDERS
class Command(BaseCommand):
    help="Create editable template entries in Django Admin for all supported providers."
    def handle(self,*args,**kwargs):
        import os
        for i,(provider,(model,vision)) in enumerate(DEFAULTS.items()):
            options={"app_id":"","market":"gb"} if provider=="adzuna" else {"country":"pk","pages":2,"publisher_search":True} if provider=="jsearch" else {"boards":""} if provider=="lever" else dict(DEFAULT_PROVIDER_OPTIONS.get(provider,{}))
            enabled=provider in PUBLIC_JOB_PROVIDERS or bool(os.getenv(provider.upper()+"_API_KEY"))
            label=LABELS.get(provider,provider.title())
            obj,created=Integration.objects.get_or_create(provider=provider,label=label,defaults={"model_name":model,"vision":vision,"priority":10+i,"enabled":enabled,"options":options})
            if not created and provider in PUBLIC_JOB_PROVIDERS and not obj.enabled:
                obj.enabled=True
                if not obj.options and options: obj.options=options
                obj.save(update_fields=["enabled","options"])
        self.stdout.write("Integration templates created/updated. Configure keys, models, options and enabled status in Admin.")
