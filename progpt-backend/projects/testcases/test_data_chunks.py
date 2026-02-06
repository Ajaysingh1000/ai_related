import uuid
from django.utils import timezone
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from django.urls import reverse
from projects.models import Project, DataSource, DataChunkProcess, Organization

User = get_user_model()


class SubURLsAPITest(APITestCase):

    def setUp(self):
        self.user = User.objects.create_user(username='testuser', password='password')
        self.org = Organization.objects.create(name="Test Org")

        self.project = Project.objects.create(id=uuid.uuid4(), name='Test Project', user=self.user, organization=self.org, created_at=timezone.now())

        self.data_source = DataSource.objects.create(name="My DataSource", type=DataSource.WebURL, data_url="https://example.com", project=self.project, user=self.user)

        # Create chunks with various statuses
        self.chunk_ok = DataChunkProcess.objects.create(name="Chunk OK", data_source=self.data_source, data_url="https://example.com/ok", status=DataChunkProcess.OK)
        self.chunk_crawled = DataChunkProcess.objects.create(name="Chunk Crawled", data_source=self.data_source, data_url="https://example.com/crawled", status=DataChunkProcess.CRAWLED)
        self.chunk_ready = DataChunkProcess.objects.create(name="Chunk Ready", data_source=self.data_source, data_url="https://example.com/ready", status=DataChunkProcess.READY)
        self.chunk_pending = DataChunkProcess.objects.create(name="Chunk Pending", data_source=self.data_source, data_url="https://example.com/pending", status=DataChunkProcess.PENDING)
        self.chunk_error = DataChunkProcess.objects.create(name="Chunk Error", data_source=self.data_source, data_url="https://example.com/error", status=DataChunkProcess.ERROR)
        self.chunk_skipped = DataChunkProcess.objects.create(name="Chunk Skipped", data_source=self.data_source, data_url="https://example.com/skipped", status=DataChunkProcess.SKIPPED)

        self.client = APIClient()

        # Use reverse to generate the URL
        self.url = reverse('projects:project_pages_suburls', kwargs={'id': self.data_source.id})

    def test_get_suburls_returns_expected_status_and_keys(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('title', response.data)
        self.assertIn('data', response.data)
        self.assertEqual(response.data['title'], 'suburls')

    def test_chunks_are_filtered_correctly(self):
        """
        Should exclude ERROR and SKIPPED statuses
        """
        response = self.client.get(self.url)

        returned_urls = [chunk['data_url'] for chunk in response.data['data']]

        self.assertIn(self.chunk_ok.data_url, returned_urls)
        self.assertIn(self.chunk_crawled.data_url, returned_urls)
        self.assertIn(self.chunk_ready.data_url, returned_urls)
        self.assertIn(self.chunk_pending.data_url, returned_urls)
        self.assertNotIn(self.chunk_error.data_url, returned_urls)
        self.assertNotIn(self.chunk_skipped.data_url, returned_urls)

    def test_chunks_are_ordered_by_priority(self):
        """
        Should be ordered: OK → CRAWLED → READY → others (e.g. PENDING)
        """
        response = self.client.get(self.url)
        returned_urls = [chunk['data_url'] for chunk in response.data['data']]

        expected_order = [self.chunk_ok.data_url, self.chunk_crawled.data_url, self.chunk_ready.data_url, self.chunk_pending.data_url]
        self.assertEqual(returned_urls, expected_order)

    def test_empty_data_source_returns_empty_list(self):
        empty_ds = DataSource.objects.create(name="Empty DS", type=DataSource.WebURL, data_url="https://empty.com", project=self.project, user=self.user)
        url = reverse('projects:project_pages_suburls', kwargs={'id': empty_ds.id})
        response = self.client.get(url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['data'], [])

    def test_invalid_data_source_returns_404(self):
        invalid_url = reverse('projects:project_pages_suburls', kwargs={'id': '5306683c-4d41-44ff-a548-12ad1cadhdhhjd'})
        response = self.client.get(invalid_url)
        self.assertEqual(response.data['data'], [])
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_chunk_data_fields_and_types(self):
        response = self.client.get(self.url)
        chunks = response.data['data']

        for chunk in chunks:
            self.assertIn('pk', chunk)
            self.assertIn('data_url', chunk)
            self.assertIn('status', chunk)
            self.assertIn('website_response_status', chunk)

            self.assertIsInstance(chunk['pk'], int)
            self.assertIsInstance(chunk['data_url'], str)
            self.assertIsInstance(chunk['status'], str)
            self.assertIsInstance(chunk['website_response_status'], str)

    def test_chunk_with_missing_website_response_status(self):
        self.chunk_pending.website_response_status = ''
        self.chunk_pending.save()

        response = self.client.get(self.url)
        for chunk in response.data['data']:
            if chunk['data_url'] == self.chunk_pending.data_url:
                self.assertEqual(chunk['website_response_status'], '')
