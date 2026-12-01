from django.apps import AppConfig


class VocabularyConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'vocabulary'

    def ready(self):
        from django.contrib.auth import get_user_model
        from django.db.models.signals import post_save

        from .models import UserProfile

        User = get_user_model()

        def create_profile(sender, instance, created, **kwargs):
            if not created:
                return
            try:
                UserProfile.objects.get_or_create(user=instance)
            except Exception:
                # Avoid blocking user creation if migrations are mid-deploy.
                import logging

                logging.getLogger(__name__).exception('Could not create UserProfile for %s', instance.pk)

        post_save.connect(create_profile, sender=User, dispatch_uid='vocabulary_create_profile')
