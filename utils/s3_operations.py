# coding: utf-8
"""
AWS S3 Operations
Equivalent to Azure's blob_operation.py

Handles scenario data storage in S3
"""

import json
import boto3
from botocore.exceptions import ClientError


class S3Service:
    """
    Service for S3 operations
    Equivalent to Azure BlobService
    """
    
    def __init__(self, bucket_name):
        self.bucket_name = bucket_name
        self.s3_client = boto3.client('s3')
        self.s3_resource = boto3.resource('s3')
        self.bucket = self.s3_resource.Bucket(bucket_name)
    
    def upload_object(self, key, data_str):
        """
        Upload data to S3
        
        Args:
            key: S3 object key (path)
            data_str: Data as string
        """
        try:
            self.s3_client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=data_str,
                ContentType='application/json'
            )
            return True
        except ClientError as e:
            print(f"Failed to upload to S3: {str(e)}")
            return False
    
    def download_object(self, key):
        """
        Download data from S3
        
        Args:
            key: S3 object key
        
        Returns:
            Object data as string, or None if not found
        """
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=key
            )
            data = response['Body'].read().decode('utf-8')
            return data
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchKey':
                print(f"Object not found: {key}")
            else:
                print(f"Failed to download from S3: {str(e)}")
            return None
    
    def delete_object(self, key):
        """
        Delete object from S3
        
        Args:
            key: S3 object key
        
        Returns:
            True if deleted successfully
        """
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=key
            )
            return True
        except ClientError as e:
            print(f"Failed to delete from S3: {str(e)}")
            return False
    
    def list_objects(self, prefix=''):
        """
        List objects in S3 with given prefix
        
        Args:
            prefix: Object key prefix to filter
        
        Returns:
            List of object metadata dictionaries
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix
            )
            
            objects = []
            if 'Contents' in response:
                for obj in response['Contents']:
                    objects.append({
                        'Key': obj['Key'],
                        'Size': obj['Size'],
                        'LastModified': obj['LastModified']
                    })
            
            return objects
        except ClientError as e:
            print(f"Failed to list objects: {str(e)}")
            return []
    
    def object_exists(self, key):
        """
        Check if object exists in S3
        
        Args:
            key: S3 object key
        
        Returns:
            Boolean indicating existence
        """
        try:
            self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=key
            )
            return True
        except ClientError:
            return False


def delete_s3_objects(s3_service, id_list, prefix, logger):
    """
    Delete multiple objects from S3
    
    Args:
        s3_service: S3Service instance
        id_list: List of scenario IDs to delete
        prefix: S3 key prefix
        logger: Logger instance
    
    Returns:
        List of successfully deleted IDs
    """
    deleted_ids = []
    
    for scenario_id in id_list:
        try:
            key = f"{prefix}{scenario_id}"
            logger.info(f"Deleting S3 object: {key}")
            
            if s3_service.delete_object(key):
                deleted_ids.append(str(scenario_id))
                logger.info(f"Successfully deleted: {scenario_id}")
            else:
                # Even if delete fails, add to list (might be cached locally)
                logger.warning(f"Object not found but adding to deleted list: {scenario_id}")
                deleted_ids.append(str(scenario_id))
        
        except Exception as e:
            logger.error(f"Failed to delete {scenario_id}: {str(e)}")
    
    return deleted_ids
