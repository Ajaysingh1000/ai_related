import traceback
from django.db.models.signals import post_save
from django.dispatch import receiver
from projects.models import DataChunkProcess, DataSource, Project, McpProvider, ProjectMcpBinding
from progpt_backend.llm.embeddings import create_text_to_embeddings

# from projects.llm.file_processing import orchestrate_file


@receiver(post_save, sender=DataChunkProcess)
def handle_datachunk_save(sender, instance: DataChunkProcess, created, **kwargs):
    """
    How It Works?
    1. filter(data_source=data_source_instance) → Selects all relevant chunk_instances.
    2. .exclude(status=DataChunkProcess.OK) → Checks if any instance does NOT have status = OK.
    3. .exists() → Returns True if at least one instance does not have OK.
    4. not ... exists() → Ensures that all chunk_instances have status = OK.
    """
    if instance._state.db is not None:  # Ensures it was triggered by ORM
        if instance.data_source.type in [DataSource.Uploads, DataSource.AWS_S3]:
            if not DataChunkProcess.objects.filter(data_source=instance.data_source).exclude(status=DataChunkProcess.READY).exists():
                create_text_to_embeddings.delay(instance.data_source.pk)
        elif instance.data_source.type == DataSource.WebURL:
            if not DataChunkProcess.objects.filter(data_source=instance.data_source).exclude(status__in=[DataChunkProcess.READY, DataChunkProcess.ERROR, DataChunkProcess.SKIPPED]).exists():
                create_text_to_embeddings.delay(instance.data_source.pk)
        elif instance.data_source.type == DataSource.SiteMap:
            if not DataChunkProcess.objects.filter(data_source=instance.data_source).exclude(status__in=[DataChunkProcess.READY, DataChunkProcess.ERROR, DataChunkProcess.SKIPPED]).exists():
                create_text_to_embeddings.delay(instance.data_source.pk)
        elif instance.data_source.type == DataSource.OneDrive:
            if not DataChunkProcess.objects.filter(data_source=instance.data_source).exclude(status__in=[DataChunkProcess.READY, DataChunkProcess.ERROR, DataChunkProcess.SKIPPED]).exists():
                create_text_to_embeddings.delay(instance.data_source.pk)
        elif instance.data_source.type == DataSource.GoogleDrive:
            if not DataChunkProcess.objects.filter(data_source=instance.data_source).exclude(status__in=[DataChunkProcess.READY, DataChunkProcess.ERROR, DataChunkProcess.SKIPPED]).exists():
                create_text_to_embeddings(instance.data_source.pk)
            # pass


@receiver(post_save, sender=Project)
def create_default_mcp_bindings(sender, instance, created, **kwargs):
    """
    Automatically create default MCP bindings when a new project is created.
    Creates AWS Knowledge MCP binding with is_enabled=False.
    """
    try:
        if created:  # Only for new projects

            # Get or create AWS Knowledge MCP provider (ensure default exists)
            McpProvider.objects.get_or_create(name='AWS Knowledge', defaults={'protocol': 'http', 'host': 'localhost', 'port': 8080, 'is_active': False})

            # Create bindings for ALL existing MCP providers
            providers = McpProvider.objects.all()
            for provider in providers:
                binding, created_binding = ProjectMcpBinding.objects.get_or_create(project=instance, mcp_provider=provider, defaults={'is_enabled': False, 'credentials': {}})
                if created_binding:
                    print(f"MCP binding created: {binding.id} for provider {provider.name} -> project {instance.name}")

        else:
            print(f"Signal triggered for existing project: {instance.name} (ID: {instance.id})")
    except Exception as e:
        print(f"Error in MCP signal: {str(e)}")
        traceback.print_exc()
