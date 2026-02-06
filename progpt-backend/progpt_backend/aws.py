import boto3
import os
from django.conf import settings
import mimetypes
from projects.const import FILE_TYPES
from progpt_backend.utils import get_response_messages
from PIL import Image
from io import BytesIO
from progpt_backend.utils import encrypt_data, decrypt_data
from projects.models import DataSource

MESSAGES = get_response_messages()


class S3:
    def __init__(
        self,
        bucket_name=None,
        aws_access_key_id=None,
        aws_secret_access_key=None,
        region_name=None,
    ):
        self.bucket_name = bucket_name or settings.AWS_STORAGE_BUCKET_NAME
        self.region_name = region_name or settings.AWS_S3_REGION_NAME

        self.s3_client = boto3.client(
            's3',
            aws_access_key_id=aws_access_key_id or settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=aws_secret_access_key or settings.AWS_SECRET_ACCESS_KEY,
            region_name=self.region_name,
        )

    def delete(self, pattern, filepath):
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=f'{settings.ENVIRONMENT}/{filepath}/{pattern}',
            )
            print(f'Deleted {pattern} from S3.')
        except Exception as e:
            print(f'Error deleting {pattern} from S3: {e}')

    def post(self, filename, file, filepath, to_be_compressed=False):
        file_ins = file
        try:
            if to_be_compressed:
                # Skip thumbnail creation for GIF files
                if filename.lower().endswith('.gif'):
                    pass
                else:
                    try:
                        with Image.open(file) as img:
                            img.thumbnail((128, 128))

                            if img.mode in ('RGBA', 'P'):
                                img = img.convert('RGB')

                            file_ins = BytesIO()
                            img.save(file_ins, format='JPEG')
                            file_ins.seek(0)
                    except Exception as e:
                        print(f"Error while creating thumbnail {e}")
                        pass

            mime_type, _ = mimetypes.guess_type(filename)
            self.s3_client.upload_fileobj(
                file_ins,
                self.bucket_name,
                f'{settings.ENVIRONMENT}/{filepath}/{filename}',
                ExtraArgs={'ContentType': mime_type},
            )
            print(f'Uploaded {filename} to S3.')
        except Exception as e:
            print(f'Error uploading {filename} to S3: {e}')

    def get_obj_from_s3(self, data_instance, filepath):
        """
        Download or read all the data from a file and return binary value
        for aws resource have to create that instance everytime
        """
        try:
            filename = data_instance.data_url
            if data_instance.type == DataSource.AWS_S3:
                bucket_data = data_instance.bucket_data
                access_key = decrypt_data(bucket_data.aws_access_key_id)
                secret_key = decrypt_data(bucket_data.aws_secret_access_key)
                region_name = bucket_data.aws_region
                bucket = bucket_data.bucket_name

                s3_instance = S3(bucket, access_key, secret_key, region_name)

                s3_file = s3_instance.s3_client.get_object(
                    Bucket=bucket,
                    Key=filename,
                )
                return s3_file

            s3_file = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=f'{settings.ENVIRONMENT}/{filepath}/{filename}',
            )
            print(f'Got file {filename} from S3.')
            return s3_file
        except Exception as e:
            print(f'Error Downloading {filename} to S3: {e}')

    def presigned_url(self, profile_img, filepath, content_disposition, content_type, **kwargs):
        try:
            Bucket = kwargs.get('bucket', None)
            Key = kwargs.get('key', None)

            params = {
                'Bucket': self.bucket_name,
                'Key': f'{settings.ENVIRONMENT}/{filepath}/{profile_img}',
            }

            if Bucket:
                params['Bucket'] = Bucket
            if Key:
                params['Key'] = Key

            if content_disposition:
                params['ResponseContentDisposition'] = content_disposition

            # Add content type only if provided
            if content_type:
                params['ResponseContentType'] = content_type
            profile_path = self.s3_client.generate_presigned_url(
                'get_object',
                Params=params,
                ExpiresIn=86400,
            )
            return profile_path
        except Exception as e:
            print(f'Error generating presigned URL for {profile_img}: {e}')
            return None

    def upload_file_to_s3(self, binary_file, filename, key):
        try:
            self.s3_client.upload_fileobj(binary_file, self.bucket_name, f'{settings.ENVIRONMENT}/{key}/{filename}')
            print(f'File {filename} uploaded to bucket progpt.')
        except Exception as e:
            print(f'An error occurred: {e}')
            return False

    def check_file_extension(self, filepath):
        if any(filepath.lower().endswith(f'.{file_type}') for file_type in FILE_TYPES):
            pass
        else:
            raise ValueError(MESSAGES['create-project.file-format-error'])

    def list_all_files_recursive(self, bucket, prefix=""):
        """
        return all the files from a folder flder
        """
        paginator = self.s3_client.get_paginator('list_objects_v2')
        operation_parameters = {'Bucket': bucket, 'Prefix': prefix, 'Delimiter': '/'}
        all_files = []
        for page in paginator.paginate(**operation_parameters):
            for obj in page.get('Contents', []):
                all_files.append(obj['Key'])
            for cp in page.get('CommonPrefixes', []):
                sub_prefix = cp['Prefix']
                all_files.extend(self.list_all_files_recursive(bucket, sub_prefix))

        return all_files
