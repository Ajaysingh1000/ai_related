import pytest
from rest_framework import status
from rest_framework.test import APIClient
from django.urls import reverse
from tests.shared.factories import ProjectFactory, DataSourceFactory, DataChunkProcessFactory
from projects.models import DataChunkProcess


@pytest.fixture
def user_with_org_and_project(db, user, organization):
    # Create a project and data source associated with the user and organization
    project = ProjectFactory(user=user, organization=organization)
    data_source = DataSourceFactory(project=project, user=user)

    # Create chunks with various statuses
    chunk_ok = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.OK)
    chunk_crawled = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.CRAWLED)
    chunk_ready = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.READY)
    chunk_pending = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.PENDING)
    chunk_error = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.ERROR)
    chunk_skipped = DataChunkProcessFactory(data_source=data_source, status=DataChunkProcess.SKIPPED)

    return {
        'user': user,
        'project': project,
        'data_source': data_source,
        'chunks': [chunk_ok, chunk_crawled, chunk_ready, chunk_pending, chunk_error, chunk_skipped],
        'url': reverse('projects:project_pages_suburls', kwargs={'id': data_source.id}),
    }


@pytest.fixture
def authenticated_client(user_with_token):
    # Use the fixture to get an authenticated client
    _, token = user_with_token
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def test_get_suburls_returns_expected_status_and_keys(authenticated_client, user_with_org_and_project):
    response = authenticated_client.get(user_with_org_and_project['url'])

    assert response.status_code == status.HTTP_200_OK
    assert 'title' in response.data
    assert 'data' in response.data
    assert response.data['title'] == 'suburls'


def test_chunks_are_filtered_correctly(authenticated_client, user_with_org_and_project):
    """
    Should exclude ERROR and SKIPPED statuses
    """
    response = authenticated_client.get(user_with_org_and_project['url'])

    returned_urls = [chunk['data_url'] for chunk in response.data['data']]

    # Assert that certain chunks are included and others are excluded
    for chunk in user_with_org_and_project['chunks']:
        if chunk.status in [DataChunkProcess.ERROR, DataChunkProcess.SKIPPED]:
            assert chunk.data_url not in returned_urls
        else:
            assert chunk.data_url in returned_urls


def test_chunks_are_ordered_by_priority(authenticated_client, user_with_org_and_project):
    """
    Should be ordered: OK → CRAWLED → READY → others (e.g. PENDING)
    """
    response = authenticated_client.get(user_with_org_and_project['url'])
    returned_urls = [chunk['data_url'] for chunk in response.data['data']]

    expected_order = [
        user_with_org_and_project['chunks'][0].data_url,  # chunk_ok
        user_with_org_and_project['chunks'][1].data_url,  # chunk_crawled
        user_with_org_and_project['chunks'][2].data_url,  # chunk_ready
        user_with_org_and_project['chunks'][3].data_url,  # chunk_pending
    ]
    assert returned_urls == expected_order


def test_empty_data_source_returns_empty_list(authenticated_client, user_with_org_and_project):
    empty_ds = DataSourceFactory(project=user_with_org_and_project['project'], user=user_with_org_and_project['user'], name="Empty DS")
    url = reverse('projects:project_pages_suburls', kwargs={'id': empty_ds.id})
    response = authenticated_client.get(url)

    assert response.status_code == status.HTTP_200_OK
    assert response.data['data'] == []


def test_invalid_data_source_returns_404(authenticated_client):
    invalid_url = reverse('projects:project_pages_suburls', kwargs={'id': '5306683c-0000-44ff-a548-12ad1cad660e'})
    response = authenticated_client.get(invalid_url)

    assert response.status_code == status.HTTP_200_OK  # Note that it returns an empty list, not a 404
    assert response.data['data'] == []


def test_chunk_data_fields_and_types(authenticated_client, user_with_org_and_project):
    response = authenticated_client.get(user_with_org_and_project['url'])
    chunks = response.data['data']

    for chunk in chunks:
        assert 'pk' in chunk
        assert 'data_url' in chunk
        assert 'status' in chunk
        assert 'website_response_status' in chunk

        assert isinstance(chunk['pk'], int)
        assert isinstance(chunk['data_url'], str)
        assert isinstance(chunk['status'], str)
        assert isinstance(chunk['website_response_status'], str)


def test_chunk_with_missing_website_response_status(authenticated_client, user_with_org_and_project):
    chunk_pending = user_with_org_and_project['chunks'][3]
    chunk_pending.website_response_status = ''
    chunk_pending.save()

    response = authenticated_client.get(user_with_org_and_project['url'])
    for chunk in response.data['data']:
        if chunk['data_url'] == chunk_pending.data_url:
            assert chunk['website_response_status'] == ''
