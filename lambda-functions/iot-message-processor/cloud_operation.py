# coding: utf-8
"""
Cloud operation logic for handling IoT messages
AWS equivalent of Azure's cloud_operation.py

This module processes different operation types: ADD, SYNC, DELETE, OTHER
"""

import json
import os
import boto3
import logging
from models.data_model import DataModel, convert_data_model
from utils.iot_core_manager import IoTCoreManager, check_and_send_message_to_device
from utils.s3_operations import S3Service, delete_s3_objects
from utils.dynamodb_utils import (
    get_dynamodb_client, update_delete_id, get_delete_ids,
    update_buy_count, get_buy_count, update_is_bought, get_is_bought
)
from utils.iot_device_info import IoTDeviceInfo

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Environment variables
S3_BUCKET_NAME = os.environ.get('S3_BUCKET_NAME', 'iot-scenario-data')
SCENARIO_USER_PREFIX = 'scenario-user/'
SCENARIO_SQUARE_PREFIX = 'scenario-square/'
DYNAMODB_TABLE_USER = os.environ.get('DYNAMODB_TABLE_USER', 'iot-users')
DYNAMODB_TABLE_DELETED = os.environ.get('DYNAMODB_TABLE_DELETED', 'iot-deleted-messages')
DYNAMODB_TABLE_SQUARE_BUY = os.environ.get('DYNAMODB_TABLE_SQUARE_BUY', 'iot-square-buy')
DYNAMODB_TABLE_SQUARE_COUNT = os.environ.get('DYNAMODB_TABLE_SQUARE_COUNT', 'iot-square-count')


def action_by_received(event):
    """
    Main entry point for processing received IoT messages
    Maps to Azure's action_by_received function
    
    Args:
        event: Event from IoT Core containing message and metadata
    """
    logger.info("Starting to process IoT message")
    
    # Extract event properties
    device_info = get_event_properties(event)
    
    # Initialize AWS clients
    iot_manager = IoTCoreManager()
    s3_service = S3Service(S3_BUCKET_NAME)
    
    # Get message body
    event_data = event.get('payload', {})
    if isinstance(event_data, str):
        event_data = json.loads(event_data)
    
    action = device_info.operation_type
    logger.info(f"Processing operation type: {action}")
    
    # Route to appropriate handler
    if action == "OTHER":
        other_data(device_info, iot_manager, s3_service, event_data)
    elif action == "ADD":
        add_data(device_info, iot_manager, s3_service, event_data)
    elif action == "SYNC":
        sync_data(device_info, iot_manager, s3_service, event_data)
    elif action == "DELETE":
        delete_data(device_info, iot_manager, s3_service, event_data)


def add_data(device_info, iot_manager, s3_service, event_json):
    """
    Handle ADD operation - save data to S3 and notify other devices
    """
    try:
        logger.info("[ADD] Starting to save data")
        save_data_to_s3(s3_service, event_json)
    except Exception as e:
        logger.error(f"[ADD] Failed to save data to S3: {str(e)}")
    
    data_str = json.dumps(event_json)
    target_device_list = []
    
    # Determine target devices based on sender type
    if device_info.device_type == "CAR":
        target_device_list = device_info.phone_list
    elif device_info.device_type == "PHONE":
        target_device_list = device_info.car_list
    
    # Send to target devices
    try:
        for device_id in target_device_list:
            check_and_send_message_to_device(iot_manager, device_id, data_str, "ADD", logger)
    except Exception as e:
        logger.error(f"[ADD] Failed to send message to devices: {str(e)}")


def other_data(device_info, iot_manager, s3_service, event_json):
    """
    Handle OTHER operation - typically for adding square marketplace data
    """
    square_data = None
    square_id = ""
    
    try:
        square = event_json.get("ScenarioSquare", {})
        if square and square.get("addID"):
            square_id = str(square["addID"])
            key = f"{SCENARIO_SQUARE_PREFIX}{square_id}"
            square_data = s3_service.download_object(key)
        else:
            logger.warning("[OTHER] No required addID attribute from device message")
    except Exception as e:
        logger.warning(f"[OTHER] Failed to get square data: {str(e)}")
    
    if square_data:
        message_str = set_add_message(device_info, square_id, square_data)
        target_device_list = device_info.phone_list + device_info.car_list
        
        logger.info(f"[OTHER] Sending to devices: {target_device_list}")
        for device_id in target_device_list:
            try:
                check_and_send_message_to_device(iot_manager, device_id, message_str, "OTHER", logger)
            except Exception as e:
                logger.error(f"[OTHER] Failed to send to {device_id}: {str(e)}")


def set_add_message(device_info, square_id, data_str):
    """
    Prepare message for adding square scenario
    """
    user_json = json.loads(data_str)
    square_json = user_json.copy()
    user_data_list = [user_json]
    
    mes_dict = convert_data_model(user_data_list, [], "ScenarioUser")
    
    # Update purchase information
    square_id_list = [str(square_id)]
    update_is_bought(device_info.user_id, square_id_list)
    square_json["userBought"] = True
    
    # Update buy count
    count = update_buy_count(square_id)
    square_json["buyCount"] = count
    
    square_dict = convert_data_model([square_json], [], "ScenarioSquare")
    mes_dict.update(square_dict)
    
    return json.dumps(mes_dict)


def save_data_to_s3(s3_service, event_json):
    """
    Save scenario data to S3
    """
    logger.info("[ADD] Saving data to S3")
    
    for key, value in event_json.items():
        if key == "ScenarioUser":
            prefix = SCENARIO_USER_PREFIX
            parse_and_save_s3(s3_service, prefix, value)
        elif key == "ScenarioSquare":
            # Currently no action for square data in original implementation
            pass


def parse_and_save_s3(s3_service, prefix, content_val):
    """
    Parse content and save individual blobs to S3
    """
    if content_val:
        blob_list = content_val.get("content", [])
        if not isinstance(blob_list, list):
            return
        
        for blob in blob_list:
            file_id = str(blob.get('id'))
            key = f"{prefix}{file_id}"
            logger.info(f"Saving to S3: {key}")
            s3_service.upload_object(key, json.dumps(blob))
            logger.info(f"[ADD] Finished uploading: {file_id}")


def sync_data(device_info, iot_manager, s3_service, event_json):
    """
    Handle SYNC operation - send all data from cloud to requesting device
    """
    logger.info("[SYNC] Starting sync operation")
    
    # Get complete message with all scenarios
    message_dict = get_whole_message(device_info, s3_service)
    message_str = json.dumps(message_dict)
    
    try:
        device_id = device_info.device_id
        send_status = check_and_send_message_to_device(
            iot_manager, device_id, message_str, "SYNC", logger
        )
        
        # If successful, clear the deleted message queue for this device
        if send_status:
            clear_deleted_messages(device_info.user_id, device_id)
    except Exception as e:
        logger.error(f"[SYNC] Failed to sync: {str(e)}")


def get_whole_message(device_info, s3_service):
    """
    Retrieve complete scenario data for sync
    """
    user_data = convert_scenario_message(
        s3_service, SCENARIO_USER_PREFIX, "ScenarioUser", device_info
    )
    square_data = convert_scenario_message(
        s3_service, SCENARIO_SQUARE_PREFIX, "ScenarioSquare", device_info
    )
    user_data.update(square_data)
    
    logger.info(f"[SYNC] Complete message prepared")
    return user_data


def convert_scenario_message(s3_service, prefix, scenario_type, device_info):
    """
    Convert S3 objects to message format
    """
    data = {}
    try:
        deleted_list = []
        if scenario_type == "ScenarioUser":
            deleted_list = get_delete_ids(device_info.user_id, device_info.device_id)
        
        blob_list = get_target_objects(s3_service, prefix, scenario_type, device_info)
        data = convert_data_model(blob_list, deleted_list, scenario_type)
    except Exception as e:
        logger.warning(f"Failed to convert scenario message: {str(e)}")
    
    return data


def get_target_objects(s3_service, prefix, scenario_type, device_info):
    """
    Retrieve scenario objects from S3
    """
    data_list = []
    try:
        objects = s3_service.list_objects(prefix)
        for obj in objects:
            logger.info(f"Processing object: {obj['Key']}")
            data_str = s3_service.download_object(obj['Key'])
            data_json = json.loads(data_str)
            
            # Add purchase info for square scenarios
            if scenario_type == "ScenarioSquare":
                square_id = obj['Key'].replace(prefix, '')
                square_info = get_buy_and_count_info(device_info.user_id, square_id, scenario_type)
                data_json.update(square_info)
            
            data_list.append(data_json)
    except Exception as e:
        logger.warning(f"Failed to list objects with prefix {prefix}: {str(e)}")
    
    return data_list


def get_buy_and_count_info(user_id, square_id, scenario_type):
    """
    Get purchase status and buy count for square scenarios
    """
    square_dict = {}
    if scenario_type == "ScenarioSquare":
        bought_status = get_is_bought(user_id, square_id)
        square_dict["userBought"] = bought_status if bought_status else False
        
        count = get_buy_count(square_id)
        square_dict["buyCount"] = count
    
    return square_dict


def delete_data(device_info, iot_manager, s3_service, event_json):
    """
    Handle DELETE operation - delete from S3 and notify devices
    """
    logger.info("[DELETE] Starting delete operation")
    
    user_data = event_json.get("ScenarioUser", {})
    scenario_id_list = user_data.get('deletedID', [])
    
    # Delete from S3
    deleted_id_list = delete_s3_objects(
        s3_service, scenario_id_list, SCENARIO_USER_PREFIX, logger
    )
    
    if deleted_id_list:
        # Prepare delete message
        mes_dict = convert_data_model([], deleted_id_list, "ScenarioUser")
        message_str = json.dumps(mes_dict)
        
        # Send to all associated devices
        target_device_list = device_info.phone_list + device_info.car_list
        logger.info(f"[DELETE] Sending delete notification to: {target_device_list}")
        
        for device_id in target_device_list:
            try:
                status = check_and_send_message_to_device(
                    iot_manager, device_id, message_str, "DELETE", logger
                )
                
                # If device is offline, store delete IDs for later sync
                if not status:
                    update_delete_id(device_info.user_id, device_id, deleted_id_list)
            except Exception as e:
                logger.error(f"[DELETE] Failed to notify {device_id}: {str(e)}")


def clear_deleted_messages(user_id, device_id):
    """
    Clear deleted message queue after successful sync
    """
    dynamodb = boto3.resource('dynamodb')
    table = dynamodb.Table(DYNAMODB_TABLE_DELETED)
    
    try:
        table.delete_item(
            Key={
                'user_id': user_id,
                'device_id': device_id
            }
        )
        logger.info(f"Cleared deleted messages for {device_id}")
    except Exception as e:
        logger.error(f"Failed to clear deleted messages: {str(e)}")


def get_event_properties(event):
    """
    Extract device and user information from event
    Maps to Azure's get_event_prop function
    """
    device_type = event.get('device_type', 'UNKNOWN')
    operation_type = event.get('operation_type', 'SYNC')
    device_id = event.get('device_id', '')
    user_id = event.get('user_id', '')
    
    logger.info(f"User ID: {user_id}, Device: {device_id}, Type: {device_type}, Op: {operation_type}")
    
    # Create device info object
    device_info = IoTDeviceInfo(user_id, device_type, device_id, operation_type)
    device_info.load_user_data()
    
    return device_info
