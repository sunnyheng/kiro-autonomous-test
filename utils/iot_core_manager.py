# coding: utf-8
"""
AWS IoT Core Manager
Equivalent to Azure's iot_hub_cloud_service.py

Handles device shadow operations and message publishing to IoT devices
"""

import json
import time
import boto3
from botocore.exceptions import ClientError


class IoTCoreManager:
    """
    Manager for AWS IoT Core operations
    Equivalent to Azure IoTHubRegistryManager
    """
    
    def __init__(self):
        self.iot_client = boto3.client('iot')
        self.iot_data_client = boto3.client('iot-data')
    
    def publish_message_to_device(self, device_id, message_str, props):
        """
        Publish message to device via IoT Core
        Uses device-specific MQTT topic
        
        Args:
            device_id: Target device ID
            message_str: Message payload as string
            props: Message properties (metadata)
        """
        topic = f"device/{device_id}/commands"
        
        # Create message envelope with properties
        envelope = {
            'message': message_str,
            'properties': props
        }
        
        try:
            response = self.iot_data_client.publish(
                topic=topic,
                qos=1,
                payload=json.dumps(envelope)
            )
            return True
        except ClientError as e:
            print(f"Failed to publish to {device_id}: {str(e)}")
            return False
    
    def get_device_shadow(self, device_id):
        """
        Get device shadow to check connection state
        
        Args:
            device_id: Device thing name
        
        Returns:
            Device shadow document or None
        """
        try:
            response = self.iot_data_client.get_thing_shadow(
                thingName=device_id
            )
            shadow_doc = json.loads(response['payload'].read())
            return shadow_doc
        except ClientError as e:
            print(f"Failed to get shadow for {device_id}: {str(e)}")
            return None
    
    def is_device_connected(self, device_id):
        """
        Check if device is currently connected
        
        Args:
            device_id: Device thing name
        
        Returns:
            Boolean indicating connection status
        """
        shadow = self.get_device_shadow(device_id)
        if shadow:
            # Check timestamp of last update
            metadata = shadow.get('metadata', {})
            reported = metadata.get('reported', {})
            
            # If last update was within last 5 minutes, consider connected
            if reported:
                last_update = max(reported.values(), default=0)
                current_time = int(time.time())
                if current_time - last_update < 300:  # 5 minutes
                    return True
        
        return False
    
    def delete_shadow_messages(self, device_id):
        """
        Clear device shadow (equivalent to purging message queue in Azure)
        
        Args:
            device_id: Device thing name
        """
        try:
            self.iot_data_client.delete_thing_shadow(thingName=device_id)
            print(f"Cleared shadow for {device_id}")
        except ClientError as e:
            print(f"Failed to clear shadow: {str(e)}")


def generate_message_props(operation_type):
    """
    Generate message properties including expiration time
    
    Args:
        operation_type: Type of operation (ADD, SYNC, DELETE, OTHER)
    
    Returns:
        Dictionary of message properties
    """
    current_timestamp = int(time.time())
    expiry_timestamp = (current_timestamp + 500) * 1000  # 500 seconds from now
    
    props = {
        'expiryTimeUtc': expiry_timestamp,
        'contentType': 'application/json',
        'operation_type': operation_type,
        'currentTime': current_timestamp
    }
    
    return props


def check_and_send_message_to_device(iot_manager, device_id, message_str, message_type, logger):
    """
    Check device connection and send message if connected
    
    Args:
        iot_manager: IoTCoreManager instance
        device_id: Target device ID
        message_str: Message payload
        message_type: Type of message (ADD, SYNC, DELETE, OTHER)
        logger: Logger instance
    
    Returns:
        True if message sent successfully, False if device offline, None on error
    """
    try:
        is_connected = iot_manager.is_device_connected(device_id)
        
        logger.info(f"[{message_type}] Device ({device_id}) connected: {is_connected}")
        
        if is_connected:
            props = generate_message_props(message_type)
            logger.info(f"[{message_type}] Sending data to {device_id}")
            
            success = iot_manager.publish_message_to_device(device_id, message_str, props)
            
            if success:
                logger.info(f"[{message_type}] Successfully sent message to {device_id}")
                return True
            else:
                logger.error(f"[{message_type}] Failed to publish to {device_id}")
                return None
        else:
            logger.info(f"[{message_type}] Device {device_id} is offline")
            return False
    
    except Exception as e:
        logger.error(f"[{message_type}] Error sending to {device_id}: {str(e)}")
        return None
