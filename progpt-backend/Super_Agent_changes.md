# Pre-built Project (Global Template) Feature - API Impact Analysis

## Overview
This document provides a comprehensive analysis of all API endpoints impacted by the implementation of the "Pre-built Project" feature, where a Super Admin can create projects and assign them to specific Organizations as read-only resources.

**Total Endpoints Analyzed:** 42  
**Apps Covered:** projects, chatbot, analytics, accounts, notifications, super_admin

---

## Database Schema Changes Required

### New Models: `SuperAgentMap` and `SuperAgentCustomization`
**File:** `super_admin/models.py`

```python
class SuperAgentCustomization(models.Model):
    alias_name = models.CharField(max_length=100)
    logo_image_url = models.CharField(max_length=1000, null=True)
    background_image_url = models.CharField(max_length=1000, null=True)
    theme_color = models.CharField(max_length=100, null=True)
    is_sharing_enabled = models.BooleanField(default=False)
    is_embedded_enabled = models.BooleanField(default=False)
    is_sound_enabled = models.BooleanField(default=False)
    chatbot_dimension_data = models.JSONField(default=list, null=True)
    text_colour = models.CharField(max_length=100, null=True, default='#00000099')
    launcher_icon = models.CharField(max_length=1000, null=True)
    persona_title = models.CharField(max_length=1000, default='Ask me anything!')
    header_color = models.CharField(max_length=100, null=True, default='#45026C')
    header_text_color = models.CharField(max_length=100, null=True, default='white')
    is_collecting_leads = models.BooleanField(default=False)
    is_voice_input_enabled = models.BooleanField(default=False)
    is_image_video_response_enabled = models.BooleanField(default=False)

class SuperAgentMap(models.Model):
    agent = models.ForeignKey('projects.Project', on_delete=models.CASCADE)
    assigned_orgs = models.ForeignKey('accounts.Organization', on_delete=models.CASCADE)
    custom_settings = models.ForeignKey(SuperAgentCustomization, on_delete=models.CASCADE)
    
    class Meta:
        unique_together = ('agent', 'assigned_orgs')
```

### Modified Model: `Project`
**File:** `projects/models.py`

Add field: `is_prebuilt = models.BooleanField(default=False)`

---

## API Endpoints Impact Analysis

---

## 1. PROJECT MANAGEMENT ENDPOINTS

### 1.1 **GET** `/projects/project-list/<uuid:organization_id>/`
**File:** `projects/apis/projects.py` - `ProjectList.get()`

**Current Behavior:**
- Returns only projects owned by the organization
- Filters: `ProjectMember.objects.filter(organization_id=org_id, user=request.user.profile)`

**Required Changes:**
- **CRITICAL**: Must return TWO lists:
  1. **Owned Projects**: Projects created by the organization
  2. **Assigned Projects**: Pre-built projects assigned to the organization
  
**Implementation:**
```python
# Owned projects
owned_projects = ProjectMember.objects.filter(
    organization_id=org_id,
    user=request.user.profile,
    invitation_accepted=True,
    project__is_prebuilt=False  # Exclude pre-built
).order_by('-assigned_at')

# Assigned pre-built projects
assigned_projects = SuperAgentMap.objects.filter(
    assigned_orgs_id=org_id
).select_related('agent', 'custom_settings')

# Merge and return
return Response({
    'owned_projects': self.get_project_list(request, owned_projects),
    'assigned_projects': self.get_assigned_project_list(request, assigned_projects),
    'filter': filter_option,
    'billing': {...}
})
```

**Response Schema Change:**
```json
{
  "owned_projects": [...],
  "assigned_projects": [
    {
      "id": "uuid",
      "name": "Pre-built Project Name",
      "is_prebuilt": true,
      "is_readonly": true,
      "custom_settings": {
        "alias_name": "Custom Name",
        "logo_image_url": "url",
        "background_image_url": "url",
        "theme_color": "#45026C",
        "is_sharing_enabled": false,
        "is_embedded_enabled": false
      },
      "total_queries": 0,
      "found_items": 10,
      "type": "support_agent"
    }
  ]
}
```

---

### 1.2 **POST** `/projects/project/<uuid:organization_id>/`
**File:** `projects/apis/projects.py` - `CreateProjectView.post()`

**Current Behavior:**
- Creates new project owned by organization
- Validates plan limits

**Required Changes:**
- **NO CHANGES** - This endpoint creates regular projects only
- Pre-built projects are created via Super Admin panel

**Validation to Add:**
- Ensure `is_prebuilt` flag cannot be set via this endpoint (security)

---

### 1.3 **GET** `/projects/rename/<uuid:id>/`
**File:** `projects/apis/projects.py` - `ProjectRename.get()`

**Current Behavior:**
- Returns project details for editing

**Required Changes:**
- **CRITICAL**: Add read-only check
```python
# Check if project is assigned (not owned)
is_assigned = SuperAgentMap.objects.filter(
    agent_id=id,
    assigned_orgs=request.user.profile.last_selected_organization
).exists()

project_instance = Project.objects.get(id=id)
is_readonly = is_assigned and project_instance.is_prebuilt

return Response({
    'project_name': project_instance.name,
    'is_readonly': is_readonly,
    'is_prebuilt': project_instance.is_prebuilt,
    'can_edit': not is_readonly,
    ...
})
```

---

### 1.4 **PATCH** `/projects/rename/<uuid:id>/`
**File:** `projects/apis/projects.py` - `ProjectRename.patch()`

**Current Behavior:**
- Allows renaming project

**Required Changes:**
- **CRITICAL**: Block editing for assigned pre-built projects
```python
project_instance = Project.objects.get(id=id)

# Check if this is an assigned pre-built project
is_assigned = SuperAgentMap.objects.filter(
    agent=project_instance,
    assigned_orgs=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot modify a pre-built project. This is a read-only template.'},
        status=status.HTTP_403_FORBIDDEN
    )

# Proceed with rename...
```

---

### 1.5 **DELETE** `/projects/delete/<uuid:org_id>/<uuid:id>/`
**File:** `projects/apis/projects.py` - `DeleteProjectView.delete()`

**Current Behavior:**
- Deletes project and all associated data

**Required Changes:**
- **CRITICAL**: Block deletion of assigned pre-built projects
```python
project = Project.objects.get(id=id)

# Check if this is an assigned pre-built project
is_assigned = SuperAgentMap.objects.filter(
    agent=project,
    assigned_orgs_id=org_id
).exists()

if is_assigned and project.is_prebuilt:
    return Response(
        {'error': 'Cannot delete a pre-built project. Contact admin to unassign.'},
        status=status.HTTP_403_FORBIDDEN
    )

# Proceed with deletion...
```

---

## 2. PROJECT SETTINGS ENDPOINTS

### 2.1 **PATCH** `/projects/project-setting/<id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingChatbotUI.patch()`

**Current Behavior:**
- Updates chatbot UI settings (logo, colors, prompts)

**Required Changes:**
- **CRITICAL**: Block all settings modifications for assigned pre-built projects
```python
project_instance = Project.objects.get(id=id)

# Check if readonly
is_assigned = SuperAgentMap.objects.filter(
    agent=project_instance,
    assigned_orgs=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot modify settings of a pre-built project.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

**Applies to ALL setting endpoints:**
- Logo/Background deletion
- Custom persona updates
- Conversation settings
- Share link settings
- QA model updates

---

### 2.2 **PATCH** `/projects/chatbot/chatbot-persona/<uuid:id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingChatbotCustompersona.patch()`

**Required Changes:**
- Add read-only check (same as 2.1)

---

### 2.3 **PATCH** `/projects/chatbot/chatbot-conversation/<uuid:id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingChatbotConversationView.patch()`

**Required Changes:**
- Add read-only check (same as 2.1)

---

### 2.4 **PATCH** `/projects/chatbot/share-link/<uuid:id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingShareLinkView.patch()`

**Required Changes:**
- Add read-only check (same as 2.1)

---

### 2.5 **PATCH** `/projects/chatbot/update-qa-model/<uuid:project_id>/<uuid:org_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingUpdateQAModelView.patch()`

**Required Changes:**
- Add read-only check (same as 2.1)

---

## 3. KNOWLEDGE BASE MANAGEMENT ENDPOINTS

### 3.1 **POST** `/projects/chatbot/upload-files/<uuid:project_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingUploadFiles.post()`

**Current Behavior:**
- Uploads files to project knowledge base

**Required Changes:**
- **CRITICAL**: Block file uploads to assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = SuperAgentMap.objects.filter(
    agent=project_instance,
    assigned_orgs=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot add files to a pre-built project. Knowledge base is read-only.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 3.2 **POST** `/projects/chatbot/url-files/<uuid:project_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingURLFilesView.post()`

**Required Changes:**
- Add read-only check (same as 3.1)

---

### 3.3 **POST** `/projects/chatbot/confluence-content/<uuid:project_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingConfluence.post()`

**Required Changes:**
- Add read-only check (same as 3.1)

---

### 3.4 **POST** `/projects/chatbot/sitemap/<uuid:project_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingSitemapView.post()`

**Required Changes:**
- Add read-only check (same as 3.1)

---

### 3.5 **POST** `/projects/chatbot/aws-s3/<uuid:project_id>/`
**File:** `projects/apis/project_settings.py` - `ProjectSettingS3_Resource.post()`

**Required Changes:**
- Add read-only check (same as 3.1)

---

### 3.6 **POST** `/projects/chatbot/google-drive/<uuid:project_id>/`
**File:** `projects/apis/google_drive.py` - `ProjectSetting_GoogleDrive.post()`

**Required Changes:**
- Add read-only check (same as 3.1)

---

### 3.7 **POST** `/projects/onedrive/connect/`
**File:** `projects/apis/onedrive.py` - `RedirectToOneDriveView.post()`

**Required Changes:**
- Add read-only check before allowing OneDrive connection

---

### 3.8 **DELETE** `/projects/chatbot/pages/<uuid:id>`
**File:** `projects/apis/projects.py` - `ProjectPage.delete()`

**Current Behavior:**
- Deletes data sources from project

**Required Changes:**
- **CRITICAL**: Block deletion of data sources from assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = SuperAgentMap.objects.filter(
    agent=project_instance,
    assigned_orgs=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot delete knowledge base items from a pre-built project.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 3.9 **DELETE** `/projects/chatbot/manage-files/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageFiles.delete()`

**Required Changes:**
- Add read-only check (same as 3.8)

---

### 3.10 **DELETE** `/projects/chatbot/delete-confluence/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageConfluenceView.delete()`

**Required Changes:**
- Add read-only check (same as 3.8)

---

### 3.11 **DELETE** `/projects/chatbot/delete-url-files/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageURLFilesView.delete()`

**Required Changes:**
- Add read-only check (same as 3.8)

---

### 3.12 **POST** `/projects/bulk-recrawl/`
**File:** `projects/apis/generic.py` - `BulkRecrawl.post()`

**Required Changes:**
- Block recrawling for assigned pre-built projects

---

### 3.13 **POST** `/projects/recrawl/`
**File:** `projects/apis/generic.py` - `RecrawlData.post()`

**Required Changes:**
- Block recrawling for assigned pre-built projects

---

## 4. CONVERSATION ENDPOINTS (NO CHANGES REQUIRED)

### 4.1 **POST** `/chatbot/response/`
**File:** `chatbot/apis/` - `GetChatResponse.post()`

**Current Behavior:**
- Handles chat queries

**Required Changes:**
- **NO CHANGES** - Conversations are already segregated by `organization_id`
- Each organization's conversations are stored separately even for the same project

**Existing Logic (Already Correct):**
```python
ChatConversation.objects.filter(
    project_id=project_id,
    organization_id=user_org_id  # This ensures segregation
)
```

---

### 4.2 **GET** `/chatbot/conversation-list/<uuid:id>/`
**File:** `chatbot/apis/` - `ConversationListView.get()`

**Required Changes:**
- **NO CHANGES** - Already filters by organization

---

### 4.3 **GET** `/chatbot/all-conversation-list/<uuid:organization_id>/`
**File:** `chatbot/apis/` - `AllConversationList.get()`

**Required Changes:**
- **ENHANCEMENT**: Add flag to indicate if conversation is from pre-built project
```python
conversations = ChatConversation.objects.filter(
    organization_id=organization_id
).select_related('project')

for conv in conversations:
    conv_data = {
        ...
        'is_prebuilt_project': conv.project.is_prebuilt if conv.project else False
    }
```

---

### 4.4 **POST** `/chatbot/embed-response/`
**File:** `chatbot/apis/` - `EmbedChatResponse.post()`

**Required Changes:**
- **NO CHANGES** - Already segregated by organization

---

### 4.5 **DELETE** `/chatbot/delete-conversation/<uuid:id>/`
**File:** `chatbot/apis/` - `DeleteConversationView.delete()`

**Required Changes:**
- **NO CHANGES** - Users can delete their own conversations regardless of project type

---

### 4.6 **PATCH** `/chatbot/rename-chat/<uuid:id>/`
**File:** `chatbot/apis/` - `RenameConversationView.patch()`

**Required Changes:**
- **NO CHANGES** - Users can rename their own conversations

---

## 5. PROJECT MEMBERS ENDPOINTS

### 5.1 **POST** `/projects/add-member/<uuid:organization_id>/<uuid:project_id>/`
**File:** `projects/apis/project_members.py` - `AddMemberToProject.post()`

**Current Behavior:**
- Adds members to project

**Required Changes:**
- **CRITICAL**: Block adding members to assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = ProjectOrganizationAssignment.objects.filter(
    project=project_instance,
    organization_id=organization_id
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot add members to a pre-built project. All organization members have access.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 5.2 **DELETE** `/projects/delete-project-member/<uuid:org_id>/<uuid:project_id>/<int:member_id>/`
**File:** `projects/apis/project_members.py` - `DeleteProjectMemberAPI.delete()`

**Required Changes:**
- Add read-only check (same as 5.1)

---

### 5.3 **POST** `/projects/add-member/<uuid:organization_id>/`
**File:** `projects/apis/project_members.py` - `AddMembersToMultipleProjects.post()`

**Required Changes:**
- Filter out pre-built projects from bulk member addition

---

### 5.4 **PATCH** `/projects/members-list/<uuid:project_id>/`
**File:** `projects/apis/project_members.py` - `ProjectMemberView.patch()`

**Required Changes:**
- Block role updates for assigned pre-built projects

---

### 5.5 **POST** `/projects/add-member/project/<organization_id>/<member_id>/`
**File:** `projects/apis/project_members.py` - `AddMemberToProjectsFromOrg.post()`

**Required Changes:**
- Filter out pre-built projects from assignment

---

## 6. ANALYTICS ENDPOINTS (NO CHANGES REQUIRED)

### 6.1 **GET** `/analytics/<uuid:project_id>/`
**File:** `analytics/apis/` - `AnalyticsView.get()`

**Required Changes:**
- **NO CHANGES** - Analytics are already segregated by organization
- Each organization sees only their own conversation analytics

---

### 6.2 **GET** `/analytics/<uuid:project_id>/response-report/`
**File:** `analytics/apis/` - `ResponseReportView.get()`

**Required Changes:**
- **NO CHANGES** - Already segregated by organization

---

## 7. BILLING & PLANS ENDPOINTS (NO CHANGES REQUIRED)

### 7.1 **GET** `/projects/billing-plans/<org_id>/`
**File:** `projects/apis/billing.py` - `BrowsePlansAPI.get()`

**Required Changes:**
- **NO CHANGES** - Billing is organization-specific

---

### 7.2 **GET** `/projects/profile-billing/<org_id>/`
**File:** `projects/apis/billing.py` - `ProfileBillingAPIView.get()`

**Required Changes:**
- **NO CHANGES** - Billing is organization-specific

---

## 8. NOTIFICATIONS ENDPOINTS (NO CHANGES REQUIRED)

### 8.1 **POST** `/notifications/configure-lead-notification/`
**File:** `notifications/views.py` - `LeadNotificationViewSet.configure_notifications()`

**Required Changes:**
- **NO CHANGES** - Lead notifications are project-specific

---

### 8.2 **GET** `/notifications/get-lead-notifications-details/<uuid:project_id>/`
**File:** `notifications/views.py` - `LeadNotificationViewSet.get_sales_details()`

**Required Changes:**
- **NO CHANGES** - Already project-specific

---

## 9. ACCOUNTS ENDPOINTS (NO CHANGES REQUIRED)

### 9.1 **GET** `/accounts/organization/`
**File:** `accounts/apis/` - `OrganizationView.get()`

**Required Changes:**
- **NO CHANGES** - Organization management is independent

---

### 9.2 **GET** `/accounts/organization/<organization_id>/`
**File:** `accounts/apis/` - `OrganizationMemberView.get()`

**Required Changes:**
- **NO CHANGES** - Organization member management is independent

---

## 10. PROJECT BOT INTEGRATION ENDPOINTS

### 10.1 **POST** `/projects/teams-slack/<project_id>/`
**File:** `projects/apis/project_bot.py` - `TeamsConnectionAPIView.post()`

**Required Changes:**
- **CRITICAL**: Block Teams/Slack integration for assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = ProjectOrganizationAssignment.objects.filter(
    project=project_instance,
    organization=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot configure integrations for a pre-built project.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 10.2 **GET** `/projects/slack/connect/`
**File:** `projects/apis/project_bot.py` - `SlackOAuthView.get()`

**Required Changes:**
- Add read-only check (same as 10.1)

---

### 10.3 **POST** `/projects/generate-api-key/<org_id>/<project_id>/`
**File:** `projects/apis/project_bot.py` - `CreateApiKeyView.post()`

**Required Changes:**
- Block API key generation for assigned pre-built projects

---

## 11. EVENT LOG ENDPOINTS (NO CHANGES REQUIRED)

### 11.1 **GET** `/projects/chatbot/event-log/<uuid:id>`
**File:** `projects/apis/event_log.py` - `EventLogView.get()`

**Required Changes:**
- **NO CHANGES** - Event logs are project-specific and read-only

---

## 12. END USER CONVERSATION ENDPOINTS (NO CHANGES REQUIRED)

### 12.1 **POST** `/projects/invite-end-user/<uuid:organization_id>/<uuid:project_id>/`
**File:** `projects/apis/end_user_conversation.py` - `EndUserInvite.post()`

**Required Changes:**
- **CRITICAL**: Block end user invitations for assigned pre-built projects

---

### 12.2 **GET** `/projects/end-user-projects/<uuid:organization_id>/`
**File:** `projects/apis/end_user_conversation.py` - `EndUserProjects.get()`

**Required Changes:**
- **ENHANCEMENT**: Include assigned pre-built projects in end user project list

---

### 12.3 **DELETE** `/projects/delete-end-user/<uuid:organization_id>/<uuid:project_id>/<int:user_id>/`
**File:** `projects/apis/end_user_conversation.py` - `DeleteEndUser.delete()`

**Required Changes:**
- Block deletion for assigned pre-built projects

---

## 13. GENERIC PROJECT ENDPOINTS

### 13.1 **POST** `/projects/bulk-delete/`
**File:** `projects/apis/generic.py` - `BulkDelete.post()`

**Required Changes:**
- **CRITICAL**: Filter out assigned pre-built projects from bulk deletion

---

### 13.2 **GET** `/projects/features-access/<org_id>/`
**File:** `projects/apis/generic.py` - `FeatureAccessView.get()`

**Required Changes:**
- **NO CHANGES** - Feature access is organization-specific

---

### 13.3 **PATCH** `/projects/auto-crawl/<str:datasource_id>/`
**File:** `projects/apis/projects.py` - `AutoCrawl.patch()`

**Required Changes:**
- Block auto-crawl configuration for assigned pre-built projects

---

## 14. SUPER ADMIN ENDPOINTS (NEW)

### 14.1 **POST** `/super_admin/prebuilt-projects/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Create pre-built projects

**Implementation:**
```python
class PrebuiltProjectAPIView(APIView):
    def post(self, request):
        # Create project with is_prebuilt=True
        # Assign to Super Admin organization
        # Return project details
```

---

### 14.2 **POST** `/super_admin/assign-project/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Assign pre-built project to organizations

**Implementation:**
```python
class AssignProjectAPIView(APIView):
    def post(self, request):
        # Create ProjectOrganizationAssignment records
        # Validate organization exists
        # Return assignment details
```

**Request Body:**
```json
{
  "project_id": "uuid",
  "organization_ids": ["uuid1", "uuid2"],
  "alias_name": "Optional custom name"
}
```

---

### 14.3 **DELETE** `/super_admin/unassign-project/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Remove project assignment from organization

**Implementation:**
```python
class UnassignProjectAPIView(APIView):
    def delete(self, request):
        # Delete ProjectOrganizationAssignment record
        # Optionally archive conversations
```

---

### 14.4 **GET** `/super_admin/prebuilt-projects/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** List all pre-built projects

**Response:**
```json
{
  "prebuilt_projects": [
    {
      "id": "uuid",
      "name": "Customer Support Template",
      "assigned_to": ["Org1", "Org2"],
      "created_at": "2024-01-01",
      "knowledge_base_items": 10
    }
  ]
}
```

---

### 14.5 **GET** `/super_admin/organizations/`
**File:** `super_admin/apis/organization.py` - `OrganizationAPIView.get()`

**Required Changes:**
- **NO CHANGES** - Already lists all organizations

---

## 15. VALIDATION & PERMISSION HELPER

### 15.1 Create Utility Function
**File:** `projects/utils/permissions.py` (NEW FILE)

```python
def is_readonly_project(project_id, organization_id):
    """
    Check if project is a read-only pre-built project for the organization.
    
    Returns:
        bool: True if project is assigned (not owned) and is pre-built
    """
    try:
        project = Project.objects.get(id=project_id)
        
        # Check if organization owns the project
        is_owner = project.organization_id == organization_id
        
        if is_owner:
            return False  # Owner can edit
        
        # Check if project is assigned to organization
        is_assigned = SuperAgentMap.objects.filter(
            agent=project,
            assigned_orgs_id=organization_id
        ).exists()
        
        return is_assigned and project.is_prebuilt
        
    except Project.DoesNotExist:
        return False
```

---

## SUMMARY OF CHANGES

### Critical Endpoints (Must Block Modifications): **24 endpoints**
1. ✅ Project Rename/Update (2 endpoints)
2. ✅ Project Delete (2 endpoints)
3. ✅ All Settings Updates (5 endpoints)
4. ✅ Knowledge Base Additions (7 endpoints)
5. ✅ Knowledge Base Deletions (4 endpoints)
6. ✅ Member Management (5 endpoints)
7. ✅ Bot Integrations (3 endpoints)
8. ✅ End User Management (2 endpoints)

### Endpoints Requiring Enhancement: **3 endpoints**
1. ✅ Project List - Return owned + assigned projects separately
2. ✅ Conversation List - Add pre-built flag
3. ✅ End User Projects - Include assigned projects

### Endpoints Requiring No Changes: **15 endpoints**
1. ✅ Chat Response - Already segregated by organization
2. ✅ Analytics (2 endpoints) - Already segregated
3. ✅ Billing (2 endpoints) - Organization-specific
4. ✅ Notifications (2 endpoints) - Project-specific
5. ✅ Accounts (2 endpoints) - Independent
6. ✅ Event Logs - Read-only
7. ✅ Conversation Management (6 endpoints) - User-specific

### New Endpoints Required: **4 endpoints**
1. ✅ Super Admin: Create Pre-built Project
2. ✅ Super Admin: Assign Project to Organizations
3. ✅ Super Admin: Unassign Project
4. ✅ Super Admin: List Pre-built Projects

---

## TESTING CHECKLIST

### Functional Tests:
- [ ] Organization A can chat with assigned pre-built project
- [ ] Organization B can chat with same pre-built project
- [ ] Organization A cannot see Organization B's conversations
- [ ] Organization cannot modify pre-built project settings
- [ ] Organization cannot add/delete knowledge base items
- [ ] Organization cannot delete pre-built project
- [ ] Organization cannot add members to pre-built project
- [ ] Organization cannot configure integrations for pre-built project
- [ ] Super Admin can create pre-built projects
- [ ] Super Admin can assign/unassign projects
- [ ] Project list shows owned and assigned projects separately
- [ ] End users can access assigned pre-built projects

### Security Tests:
- [ ] Regular users cannot set `is_prebuilt=True`
- [ ] Regular users cannot bypass read-only restrictions
- [ ] API key validation for pre-built projects
- [ ] Organization isolation in conversations
- [ ] Bulk operations exclude pre-built projects

---

## MIGRATION PLAN

### Phase 1: Database
1. Create `ProjectOrganizationAssignment` model
2. Add `is_prebuilt` field to `Project` model
3. Run migrations

### Phase 2: Backend
1. Implement utility function `is_readonly_project()`
2. Update all modification endpoints with read-only checks (24 endpoints)
3. Update `ProjectList` endpoint to return assigned projects
4. Create Super Admin endpoints (4 new endpoints)
5. Update enhancement endpoints (3 endpoints)

### Phase 3: Testing
1. Unit tests for read-only checks
2. Integration tests for conversation segregation
3. End-to-end tests for Super Admin workflows
4. Security tests for bypass attempts

### Phase 4: Deployment
1. Deploy database migrations
2. Deploy backend changes
3. Update frontend to handle assigned projects
4. Update Super Admin panel

---

## ESTIMATED EFFORT

| Component | Endpoints | Effort (Hours) |
|-----------|-----------|----------------|
| Database Schema | 1 model + 1 field | 2 |
| Utility Functions | 1 helper | 2 |
| Project Management | 5 endpoints | 8 |
| Settings Management | 5 endpoints | 8 |
| Knowledge Base | 13 endpoints | 20 |
| Member Management | 5 endpoints | 8 |
| Bot Integrations | 3 endpoints | 6 |
| End User Management | 3 endpoints | 6 |
| Super Admin | 4 new endpoints | 16 |
| Enhancements | 3 endpoints | 6 |
| Testing | All endpoints | 30 |
| **TOTAL** | **42 endpoints** | **112 hours** |

---

## NOTES

1. **Conversation Segregation**: Already handled by existing `organization_id` filtering in `ChatConversation` model
2. **Knowledge Base Sharing**: Pre-built projects share the same knowledge base (embeddings) across all assigned organizations
3. **Analytics**: Each organization sees only their own conversation analytics, even for shared projects
4. **Billing**: Conversations on pre-built projects count toward the organization's query limits
5. **Updates**: When Super Admin updates pre-built project knowledge base, all assigned organizations see the updates
6. **Member Access**: All organization members automatically have access to assigned pre-built projects
7. **Integrations**: Organizations cannot configure Teams/Slack/API integrations for pre-built projects
8. **End Users**: End users can be invited to use pre-built projects but cannot modify them

---

**Document Version:** 2.0  
**Last Updated:** 2024  
**Author:** System Analysis  
**Total Endpoints:** 42 (24 critical, 3 enhancements, 15 no changes, 4 new)equired Changes:**
- Add read-only check (same as 3.1)

---

### 3.6 **DELETE** `/projects/chatbot/pages/<uuid:id>`
**File:** `projects/apis/projects.py` - `ProjectPage.delete()`

**Current Behavior:**
- Deletes data sources from project

**Required Changes:**
- **CRITICAL**: Block deletion of data sources from assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = ProjectsOrganizationAssignment.objects.filter(
    project=project_instance,
    organization=request.user.profile.last_selected_organization
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot delete knowledge base items from a pre-built project.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 3.7 **DELETE** `/projects/chatbot/manage-files/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageFiles.delete()`

**Required Changes:**
- Add read-only check (same as 3.6)

---

### 3.8 **DELETE** `/projects/chatbot/delete-confluence/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageConfluenceView.delete()`

**Required Changes:**
- Add read-only check (same as 3.6)

---

### 3.9 **DELETE** `/projects/chatbot/delete-url-files/<id>`
**File:** `projects/apis/project_settings.py` - `ProjectSettingManageURLFilesView.delete()`

**Required Changes:**
- Add read-only check (same as 3.6)

---

## 4. CONVERSATION ENDPOINTS (NO CHANGES REQUIRED)

### 4.1 **POST** `/chatbot/response/`
**File:** `chatbot/apis/` - `GetChatResponse.post()`

**Current Behavior:**
- Handles chat queries

**Required Changes:**
- **NO CHANGES** - Conversations are already segregated by `organization_id`
- Each organization's conversations are stored separately even for the same project

**Existing Logic (Already Correct):**
```python
ChatConversation.objects.filter(
    project_id=project_id,
    organization_id=user_org_id  # This ensures segregation
)
```

---

### 4.2 **GET** `/chatbot/conversation-list/<uuid:id>/`
**File:** `chatbot/apis/` - `ConversationListView.get()`

**Required Changes:**
- **NO CHANGES** - Already filters by organization

---

### 4.3 **GET** `/chatbot/all-conversation-list/<uuid:organization_id>/`
**File:** `chatbot/apis/` - `AllConversationList.get()`

**Required Changes:**
- **ENHANCEMENT**: Add flag to indicate if conversation is from pre-built project
```python
conversations = ChatConversation.objects.filter(
    organization_id=organization_id
).select_related('project')

for conv in conversations:
    conv_data = {
        ...
        'is_prebuilt_project': conv.project.is_prebuilt if conv.project else False
    }
```

---

## 5. PROJECT MEMBERS ENDPOINTS

### 5.1 **POST** `/projects/add-member/<uuid:organization_id>/<uuid:project_id>/`
**File:** `projects/apis/project_members.py` - `AddMemberToProject.post()`

**Current Behavior:**
- Adds members to project

**Required Changes:**
- **CRITICAL**: Block adding members to assigned pre-built projects
```python
project_instance = Project.objects.get(id=project_id)

is_assigned = SuperAgentMap.objects.filter(
    agent=project_instance,
    assigned_orgs_id=organization_id
).exists()

if is_assigned and project_instance.is_prebuilt:
    return Response(
        {'error': 'Cannot add members to a pre-built project. All organization members have access.'},
        status=status.HTTP_403_FORBIDDEN
    )
```

---

### 5.2 **DELETE** `/projects/delete-project-member/<uuid:org_id>/<uuid:project_id>/<int:member_id>/`
**File:** `projects/apis/project_members.py` - `DeleteProjectMemberAPI.delete()`

**Required Changes:**
- Add read-only check (same as 5.1)

---

## 6. ANALYTICS ENDPOINTS (NO CHANGES REQUIRED)

### 6.1 **GET** `/analytics/analytics/<uuid:project_id>/`
**File:** `analytics/apis/` - `AnalyticsView.get()`

**Required Changes:**
- **NO CHANGES** - Analytics are already segregated by organization
- Each organization sees only their own conversation analytics

---

## 7. SUPER ADMIN ENDPOINTS (NEW)

### 7.1 **POST** `/super_admin/prebuilt-projects/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Create pre-built projects

**Implementation:**
```python
class PrebuiltProjectAPIView(APIView):
    def post(self, request):
        # Create project with is_prebuilt=True
        # Assign to Super Admin organization
        # Return project details
```

---

### 7.2 **POST** `/super_admin/assign-project/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Assign pre-built project to organizations

**Implementation:**
```python
class AssignProjectAPIView(APIView):
    def post(self, request):
        # Create SuperAgentMap records
        # Validate organization exists
        # Return assignment details
```

**Request Body:**
```json
{
  "project_id": "uuid",
  "organization_ids": ["uuid1", "uuid2"],
  "custom_settings": {
    "alias_name": "Custom Name",
    "logo_image_url": "url",
    "theme_color": "#45026C"
  }
}
```

---

### 7.3 **DELETE** `/super_admin/unassign-project/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** Remove project assignment from organization

**Implementation:**
```python
class UnassignProjectAPIView(APIView):
    def delete(self, request):
        # Delete SuperAgentMap record
        # Optionally archive conversations
```

---

### 7.4 **GET** `/super_admin/prebuilt-projects/` (NEW)
**File:** `super_admin/apis/prebuilt_projects.py` (NEW FILE)

**Purpose:** List all pre-built projects

**Response:**
```json
{
  "prebuilt_projects": [
    {
      "id": "uuid",
      "name": "Customer Support Template",
      "assigned_to": ["Org1", "Org2"],
      "created_at": "2024-01-01",
      "knowledge_base_items": 10
    }
  ]
}
```

---

## 8. VALIDATION & PERMISSION HELPER

### 8.1 Create Utility Function
**File:** `projects/utils/permissions.py` (NEW FILE)

```python
def is_readonly_project(project_id, organization_id):
    """
    Check if project is a read-only pre-built project for the organization.
    
    Returns:
        bool: True if project is assigned (not owned) and is pre-built
    """
    try:
        project = Project.objects.get(id=project_id)
        
        # Check if organization owns the project
        is_owner = project.organization_id == organization_id
        
        if is_owner:
            return False  # Owner can edit
        
        # Check if project is assigned to organization
        is_assigned = ProjectsOrganizationAssignment.objects.filter(
            project=project,
            organization_id=organization_id,
            is_active=True
        ).exists()
        
        return is_assigned and project.is_prebuilt
        
    except Project.DoesNotExist:
        return False
```

---

## SUMMARY OF CHANGES

### Critical Endpoints (Must Block Modifications):
1. ✅ Project Rename/Update
2. ✅ Project Delete
3. ✅ All Settings Updates (UI, Persona, Conversation, Share Link, QA Model)
4. ✅ Knowledge Base Additions (Files, URLs, Confluence, Sitemap, S3)
5. ✅ Knowledge Base Deletions
6. ✅ Member Management

### Endpoints Requiring Enhancement:
1. ✅ Project List - Return owned + assigned projects separately
2. ✅ Conversation List - Add pre-built flag

### Endpoints Requiring No Changes:
1. ✅ Chat Response - Already segregated by organization
2. ✅ Analytics - Already segregated by organization
3. ✅ Project Creation - Only creates regular projects

### New Endpoints Required:
1. ✅ Super Admin: Create Pre-built Project
2. ✅ Super Admin: Assign Project to Organizations
3. ✅ Super Admin: Unassign Project
4. ✅ Super Admin: List Pre-built Projects

---

## TESTING CHECKLIST

### Functional Tests:
- [ ] Organization A can chat with assigned pre-built project
- [ ] Organization B can chat with same pre-built project
- [ ] Organization A cannot see Organization B's conversations
- [ ] Organization cannot modify pre-built project settings
- [ ] Organization cannot add/delete knowledge base items
- [ ] Organization cannot delete pre-built project
- [ ] Organization cannot add members to pre-built project
- [ ] Super Admin can create pre-built projects
- [ ] Super Admin can assign/unassign projects
- [ ] Project list shows owned and assigned projects separately

### Security Tests:
- [ ] Regular users cannot set `is_prebuilt=True`
- [ ] Regular users cannot bypass read-only restrictions
- [ ] API key validation for pre-built projects
- [ ] Organization isolation in conversations

---

## MIGRATION PLAN

### Phase 1: Database
1. Create `SuperAgentMap` and `SuperAgentCustomization` models
2. Add `is_prebuilt` field to `Project` model
3. Run migrations

### Phase 2: Backend
1. Implement utility function `is_readonly_project()`
2. Update all modification endpoints with read-only checks
3. Update `ProjectList` endpoint to return assigned projects
4. Create Super Admin endpoints

### Phase 3: Testing
1. Unit tests for read-only checks
2. Integration tests for conversation segregation
3. End-to-end tests for Super Admin workflows

### Phase 4: Deployment
1. Deploy database migrations
2. Deploy backend changes
3. Update frontend to handle assigned projects
4. Update Super Admin panel

---

## ESTIMATED EFFORT

| Component | Endpoints | Effort (Hours) |
|-----------|-----------|----------------|
| Database Schema | 1 model + 1 field | 2 |
| Utility Functions | 1 helper | 2 |
| Project Management | 5 endpoints | 8 |
| Settings Management | 8 endpoints | 12 |
| Knowledge Base | 9 endpoints | 14 |
| Member Management | 2 endpoints | 4 |
| Super Admin | 4 new endpoints | 16 |
| Testing | All endpoints | 20 |
| **TOTAL** | **29 endpoints** | **78 hours** |

---

## NOTES

1. **Conversation Segregation**: Already handled by existing `organization_id` filtering in `ChatConversation` model
2. **Knowledge Base Sharing**: Pre-built projects share the same knowledge base (embeddings) across all assigned organizations
3. **Analytics**: Each organization sees only their own conversation analytics, even for shared projects
4. **Billing**: Conversations on pre-built projects count toward the organization's query limits
5. **Updates**: When Super Admin updates pre-built project knowledge base, all assigned organizations see the updates

---

**Document Version:** 1.0  
**Last Updated:** 2024  
**Author:** System Analysis
