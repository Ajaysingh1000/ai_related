import shutil

from django.dispatch import receiver
from django.db.models.signals import post_delete

from .models import *


# @receiver(post_delete, sender=Project)
# def delete_folder(sender, instance, **kwargs):
#     folder_path = instance.folder_path
#     chroma_db_path = instance.chroma_db_path
#     try:
#         shutil.rmtree(folder_path)
#         shutil.rmtree(chroma_db_path)
#     except Exception as e:
#         pass
