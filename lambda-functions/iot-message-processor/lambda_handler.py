# coding: utf-8
"""
AWS Lambda function to process IoT messages from devices
This replaces the Azure EventHub consumer in the original implementation

Triggered by AWS IoT Core Rule when messages arrive from devices
"""

import json
import os
import logging
from cloud_operation import action_by_received

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, context):
    """
    Main Lambda handler function
    
    Event structure from IoT Core:
    {
        'topic': 'device/data',
        'payload': {message content},
        'device_id': 'car123',
        'user_id': 'user123',
        'device_type': 'CAR',
        'operation_type': 'SYNC'
    }
    """
    try:
        logger.info(f"Received IoT message: {json.dumps(event)}")
        
        # Process the message using cloud operation logic
        action_by_received(event)
        
        return {
            'statusCode': 200,
            'body': json.dumps('Message processed successfully')
        }
        
    except Exception as e:
        logger.error(f"Error processing IoT message: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps(f'Error: {str(e)}')
        }
