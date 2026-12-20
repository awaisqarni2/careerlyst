from django.core.management.base import BaseCommand
from careers.models import Integration
from careers.services.integrations import DEFAULTS,DEFAULT_PROVIDER_OPTIONS,LABELS,PUBLIC_JOB_PROVIDERS
class Command(BaseCommand):
    help="Create editable template entries in Django Admin for all supported providers."
    def handle(self,*args,**kwargs):
        import os
        for i,(provider,(model,vision)) in enumerate(DEFAULTS.items()):
            options={"app_id":"","market":"gb"} if provider=="adzuna" else {"country":"pk","pages":2,"publisher_search":True} if provider=="jsearch" else {"boards":""} if provider=="lever" else dict(DEFAULT_PROVIDER_OPTIONS.get(provider,{}))
            env_key=os.getenv(provider.upper()+"_API_KEY","").strip()
            env_model=os.getenv(provider.upper()+"_MODEL","").strip()
            enabled=provider in PUBLIC_JOB_PROVIDERS or bool(env_key)
            label=LABELS.get(provider,provider.title())
            obj,created=Integration.objects.get_or_create(provider=provider,label=label,defaults={"model_name":env_model or model,"vision":vision,"priority":10+i,"enabled":enabled,"options":options})
            if not created:
                updated_fields=[]
                if not obj.enabled and (provider in PUBLIC_JOB_PROVIDERS or (env_key and not obj.encrypted_key)):
                    obj.enabled=True
                    updated_fields.append("enabled")
                if not obj.options and options:
                    obj.options=options
                    updated_fields.append("options")
                if env_model and not obj.model_name:
                    obj.model_name=env_model
                    updated_fields.append("model_name")
                if updated_fields:
                    obj.save(update_fields=updated_fields)
        self.stdout.write("Integration templates created/updated. Configure keys, models, options and enabled status in Admin.")
