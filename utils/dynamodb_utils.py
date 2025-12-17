# coding: utf-8
"""
AWS DynamoDB utilities
Equivalent to Azure's mongo_utils.py

Handles user data, device associations, deleted messages, and square purchase tracking
"""

import os
import boto3
from botocore.exceptions import ClientError
from decimal import Decimal

# Environment variables for table names
DYNAMODB_TABLE_USER = os.environ.get('DYNAMODB_TABLE_USER', 'iot-users')
DYNAMODB_TABLE_DELETED = os.environ.get('DYNAMODB_TABLE_DELETED', 'iot-deleted-messages')
DYNAMODB_TABLE_SQUARE_BUY = os.environ.get('DYNAMODB_TABLE_SQUARE_BUY', 'iot-square-buy')
DYNAMODB_TABLE_SQUARE_COUNT = os.environ.get('DYNAMODB_TABLE_SQUARE_COUNT', 'iot-square-count')


class DynamoDBClient:
    """
    DynamoDB client wrapper
    Equivalent to Azure MongoDBClient
    """
    
    def __init__(self, table_name):
        self.dynamodb = boto3.resource('dynamodb')
        self.table = self.dynamodb.Table(table_name)
        self.table_name = table_name
    
    def get_item(self, key):
        """
        Get item from DynamoDB
        
        Args:
            key: Dictionary with partition key and sort key
        
        Returns:
            Item dictionary or None
        """
        try:
            response = self.table.get_item(Key=key)
            return response.get('Item')
        except ClientError as e:
            print(f"Failed to get item: {str(e)}")
            return None
    
    def put_item(self, item):
        """
        Put item into DynamoDB
        
        Args:
            item: Dictionary representing the item
        """
        try:
            self.table.put_item(Item=item)
            return True
        except ClientError as e:
            print(f"Failed to put item: {str(e)}")
            return False
    
    def update_item(self, key, update_expression, expression_values):
        """
        Update item in DynamoDB
        
        Args:
            key: Dictionary with partition key and sort key
            update_expression: DynamoDB update expression
            expression_values: Values for the expression
        """
        try:
            self.table.update_item(
                Key=key,
                UpdateExpression=update_expression,
                ExpressionAttributeValues=expression_values
            )
            return True
        except ClientError as e:
            print(f"Failed to update item: {str(e)}")
            return False
    
    def delete_item(self, key):
        """
        Delete item from DynamoDB
        
        Args:
            key: Dictionary with partition key and sort key
        """
        try:
            self.table.delete_item(Key=key)
            return True
        except ClientError as e:
            print(f"Failed to delete item: {str(e)}")
            return False


def get_dynamodb_client(table_name):
    """
    Get DynamoDB client for specified table
    
    Args:
        table_name: Name of DynamoDB table
    
    Returns:
        DynamoDBClient instance
    """
    return DynamoDBClient(table_name)


def update_delete_id(user_id, device_id, deleted_id_list):
    """
    Update or create deleted message record
    Used when device is offline and needs to receive delete notifications later
    
    Args:
        user_id: User identifier
        device_id: Device identifier
        deleted_id_list: List of deleted scenario IDs
    """
    client = DynamoDBClient(DYNAMODB_TABLE_DELETED)
    
    key = {
        'user_id': user_id,
        'device_id': device_id
    }
    
    # Try to get existing item
    existing_item = client.get_item(key)
    
    if existing_item:
        # Append to existing list
        existing_deleted = set(existing_item.get('deleted_id', []))
        existing_deleted.update(deleted_id_list)
        
        client.update_item(
            key,
            'SET deleted_id = :val',
            {':val': list(existing_deleted)}
        )
    else:
        # Create new item
        client.put_item({
            'user_id': user_id,
            'device_id': device_id,
            'deleted_id': deleted_id_list
        })


def get_delete_ids(user_id, device_id):
    """
    Get list of deleted IDs for a device
    
    Args:
        user_id: User identifier
        device_id: Device identifier
    
    Returns:
        List of deleted scenario IDs
    """
    client = DynamoDBClient(DYNAMODB_TABLE_DELETED)
    
    key = {
        'user_id': user_id,
        'device_id': device_id
    }
    
    item = client.get_item(key)
    if item:
        return item.get('deleted_id', [])
    return []


def get_is_bought(user_id, square_id):
    """
    Check if user has bought a square scenario
    
    Args:
        user_id: User identifier
        square_id: Square scenario ID
    
    Returns:
        Boolean indicating purchase status
    """
    client = DynamoDBClient(DYNAMODB_TABLE_SQUARE_BUY)
    
    key = {'user_id': user_id}
    item = client.get_item(key)
    
    if item:
        square_ids = item.get('square_ids', [])
        return square_id in square_ids
    
    return False


def update_is_bought(user_id, square_id_list):
    """
    Update user's purchased square scenarios
    
    Args:
        user_id: User identifier
        square_id_list: List of square scenario IDs to mark as purchased
    """
    client = DynamoDBClient(DYNAMODB_TABLE_SQUARE_BUY)
    
    key = {'user_id': user_id}
    item = client.get_item(key)
    
    if item:
        # Update existing record
        existing_squares = set(item.get('square_ids', []))
        existing_squares.update(square_id_list)
        
        client.update_item(
            key,
            'SET square_ids = :val, is_bought = :bought',
            {
                ':val': list(existing_squares),
                ':bought': True
            }
        )
    else:
        # Create new record
        client.put_item({
            'user_id': user_id,
            'square_ids': square_id_list,
            'is_bought': True
        })


def get_buy_count(square_id):
    """
    Get the purchase count for a square scenario
    
    Args:
        square_id: Square scenario ID
    
    Returns:
        Purchase count as integer
    """
    client = DynamoDBClient(DYNAMODB_TABLE_SQUARE_COUNT)
    
    key = {'square_id': square_id}
    item = client.get_item(key)
    
    if item:
        count = item.get('count', 0)
        # Convert Decimal to int if needed
        return int(count) if isinstance(count, Decimal) else count
    
    return 0


def update_buy_count(square_id):
    """
    Increment purchase count for a square scenario
    
    Args:
        square_id: Square scenario ID
    
    Returns:
        New count value
    """
    client = DynamoDBClient(DYNAMODB_TABLE_SQUARE_COUNT)
    
    key = {'square_id': square_id}
    item = client.get_item(key)
    
    if item:
        # Increment existing count
        client.update_item(
            key,
            'SET #count = #count + :inc',
            {':inc': 1}
        )
        new_count = get_buy_count(square_id)
    else:
        # Create new record with count 1
        client.put_item({
            'square_id': square_id,
            'count': 1
        })
        new_count = 1
    
    return new_count


def get_user_info(user_id):
    """
    Get user information including associated devices and IoT endpoint
    
    Args:
        user_id: User identifier
    
    Returns:
        Dictionary with user info or None
    """
    client = DynamoDBClient(DYNAMODB_TABLE_USER)
    
    key = {'user_id': user_id}
    return client.get_item(key)


def put_user_info(user_data):
    """
    Store or update user information
    
    Args:
        user_data: Dictionary with user information
                   Should include: user_id, car (list), phone (list)
    """
    client = DynamoDBClient(DYNAMODB_TABLE_USER)
    return client.put_item(user_data)
