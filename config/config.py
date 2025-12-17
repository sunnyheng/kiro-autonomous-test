# coding: utf-8
"""
Configuration for AWS IoT Backend
Equivalent to Azure's connction_string.py

Store configuration in environment variables or AWS Systems Manager Parameter Store
"""

import os

# AWS IoT Core Configuration
AWS_IOT_ENDPOINT = os.environ.get('AWS_IOT_ENDPOINT', 'your-iot-endpoint.iot.us-east-1.amazonaws.com')
AWS_REGION = os.environ.get('AWS_REGION', 'us-east-1')

# S3 Configuration
S3_BUCKET_NAME = os.environ.get('S3_BUCKET_NAME', 'iot-backend-scenario-data-dev')
SCENARIO_USER_PREFIX = 'scenario-user/'
SCENARIO_SQUARE_PREFIX = 'scenario-square/'

# DynamoDB Table Names
DYNAMODB_TABLE_USER = os.environ.get('DYNAMODB_TABLE_USER', 'iot-backend-users-dev')
DYNAMODB_TABLE_DELETED = os.environ.get('DYNAMODB_TABLE_DELETED', 'iot-backend-deleted-messages-dev')
DYNAMODB_TABLE_SQUARE_BUY = os.environ.get('DYNAMODB_TABLE_SQUARE_BUY', 'iot-backend-square-buy-dev')
DYNAMODB_TABLE_SQUARE_COUNT = os.environ.get('DYNAMODB_TABLE_SQUARE_COUNT', 'iot-backend-square-count-dev')

# Environment
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'dev')

# Logging Configuration
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
