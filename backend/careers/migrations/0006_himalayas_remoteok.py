from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("careers", "0005_job_lifecycle_jsearch")]
    operations = [
        migrations.AlterField(
            model_name="integration",
            name="provider",
            field=models.CharField(
                choices=[
                    (x, "Remote OK" if x == "remoteok" else x.title())
                    for x in (
                        "openai",
                        "groq",
                        "gemini",
                        "tavily",
                        "jooble",
                        "adzuna",
                        "greenhouse",
                        "lever",
                        "jobicy",
                        "arbeitnow",
                        "himalayas",
                        "remoteok",
                        "jsearch",
                    )
                ],
                max_length=30,
            ),
        ),
    ]
