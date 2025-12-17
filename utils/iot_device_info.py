# coding: utf-8
"""
IoT Device Information
Equivalent to Azure's iot_hub_conn_info.py

Manages device and user association data
"""

from utils.dynamodb_utils import get_user_info


class IoTDeviceInfo:
    """
    Container for device and user information
    Equivalent to Azure IoTHubConnInfo
    """
    
    def __init__(self, user_id, device_type, device_id, operation_type):
        self.user_id = user_id
        self.device_type = device_type
        self.device_id = device_id
        self.operation_type = operation_type
        self.car_list = []
        self.phone_list = []
        self.user_record = {}
    
    def load_user_data(self):
        """
        Load user information from DynamoDB
        """
        self.user_record = get_user_info(self.user_id)
        
        if self.user_record:
            self.parse_record()
        else:
            # Use default values if no record found
            print(f"Warning: No user record found for {self.user_id}")
    
    def parse_record(self):
        """
        Parse user record and extract device lists
        """
        if self.user_record:
            self.car_list = self.user_record.get('car', [])
            self.phone_list = self.user_record.get('phone', [])
            
            print(f"User {self.user_id}: Cars={self.car_list}, Phones={self.phone_list}")
