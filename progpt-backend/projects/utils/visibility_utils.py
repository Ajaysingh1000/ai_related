from django.db.models import Q
from projects.models import Project
from accounts.models import FeatureAccess


def get_visible_agents_for_organization(organization, *args, **kwargs):
    """
    Fetch all agents visible to this organization based on additive logic:
    - Public agents (is_marketplace_visible=True)
    - OR agents allowed for the organization's plan
    - OR agents explicitly allowed for this organization

    Args:
        organization: Organization instance

    Returns:
        QuerySet of visible Project instances
    """

    org_plan = kwargs.get('org_plan', None)

    # Get plan from organization.current_plan or from owner's FeatureAccess
    if not org_plan:
        org_plan = getattr(organization, 'current_plan', None)

    if not org_plan and organization.owner:
        try:
            # profile = Profile.objects.get(id=organization.owner)
            feature_access = FeatureAccess.objects.filter(profile_user=organization.owner).first()
            org_plan = feature_access.plan_name if feature_access else None
        except Exception:
            org_plan = None

    query = Q(marketplace_public=True) | Q(allowed_organizations=organization)

    if org_plan:
        query |= Q(allowed_plans=org_plan)

    agents = Project.objects.filter(is_sa_agent=True, is_active=True).filter(query).distinct()

    filters = kwargs.get('filters', {})
    tag_filter = filters.get('tag_filter')
    if tag_filter:
        tag_names = [t.strip().lower() for t in tag_filter.split(',') if t.strip()]
        if tag_names:
            agents = agents.filter(tags__name__in=tag_names).distinct()
    return agents


def get_marketplace_agents(organization, *args, **kwargs):
    """
    Alias for backward compatibility.
    """
    return get_visible_agents_for_organization(organization)
