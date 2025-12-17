#!/usr/bin/env python3
# coding: utf-8
"""
AWS IoT Device Simulator
Simulates car/phone devices sending data to AWS IoT Core

Equivalent to Azure's test_d2c_device_send_ok.py
"""

import json
import time
import argparse
from AWSIoTPythonSDK.MQTTLib import AWSIoTMQTTClient


class IoTDeviceSimulator:
    """
    Simulates an IoT device (car or phone)
    """
    
    def __init__(self, device_id, device_type, user_id, endpoint, cert_path, key_path, ca_path):
        self.device_id = device_id
        self.device_type = device_type
        self.user_id = user_id
        self.endpoint = endpoint
        
        # Initialize MQTT client
        self.client = AWSIoTMQTTClient(device_id)
        self.client.configureEndpoint(endpoint, 8883)
        self.client.configureCredentials(ca_path, key_path, cert_path)
        
        # Configure MQTT client
        self.client.configureAutoReconnectBackoffTime(1, 32, 20)
        self.client.configureOfflinePublishQueueing(-1)  # Infinite offline Publish queueing
        self.client.configureDrainingFrequency(2)  # Draining: 2 Hz
        self.client.configureConnectDisconnectTimeout(10)  # 10 sec
        self.client.configureMQTTOperationTimeout(5)  # 5 sec
        
        self.is_connected = False
    
    def connect(self):
        """Connect to AWS IoT Core"""
        try:
            self.client.connect()
            self.is_connected = True
            print(f"Device {self.device_id} connected to AWS IoT Core")
            
            # Subscribe to command topic
            command_topic = f"device/{self.device_id}/commands"
            self.client.subscribe(command_topic, 1, self.command_callback)
            print(f"Subscribed to {command_topic}")
            
            return True
        except Exception as e:
            print(f"Failed to connect: {str(e)}")
            return False
    
    def disconnect(self):
        """Disconnect from AWS IoT Core"""
        if self.is_connected:
            self.client.disconnect()
            self.is_connected = False
            print(f"Device {self.device_id} disconnected")
    
    def command_callback(self, client, userdata, message):
        """
        Callback for receiving cloud-to-device messages
        """
        print(f"\n[C2D Message Received]")
        print(f"Topic: {message.topic}")
        
        try:
            payload = json.loads(message.payload.decode('utf-8'))
            print(f"Payload: {json.dumps(payload, indent=2)}")
            
            # Extract message properties
            props = payload.get('properties', {})
            msg_content = payload.get('message', '')
            
            operation_type = props.get('operation_type', 'UNKNOWN')
            print(f"Operation Type: {operation_type}")
            
            # Parse message content
            if isinstance(msg_content, str):
                msg_content = json.loads(msg_content)
            
            # Handle different operation types
            if operation_type == "SYNC":
                print("Received SYNC response")
                self._handle_sync_response(msg_content)
            elif operation_type == "ADD":
                print("Received ADD notification")
                self._handle_add_notification(msg_content)
            elif operation_type == "DELETE":
                print("Received DELETE notification")
                self._handle_delete_notification(msg_content)
            elif operation_type == "OTHER":
                print("Received OTHER notification")
                self._handle_other_notification(msg_content)
                
        except Exception as e:
            print(f"Error processing message: {str(e)}")
    
    def _handle_sync_response(self, content):
        """Handle SYNC response"""
        user_scenarios = content.get('ScenarioUser', {})
        square_scenarios = content.get('ScenarioSquare', {})
        
        print(f"User Scenarios: {len(user_scenarios.get('content', []))} items")
        print(f"Square Scenarios: {len(square_scenarios.get('content', []))} items")
        print(f"Deleted IDs: {user_scenarios.get('deletedID', [])}")
    
    def _handle_add_notification(self, content):
        """Handle ADD notification"""
        print("New scenario added by another device")
    
    def _handle_delete_notification(self, content):
        """Handle DELETE notification"""
        user_data = content.get('ScenarioUser', {})
        deleted_ids = user_data.get('deletedID', [])
        print(f"Scenarios deleted: {deleted_ids}")
    
    def _handle_other_notification(self, content):
        """Handle OTHER notification"""
        print("Square scenario notification received")
    
    def send_message(self, operation_type, payload):
        """
        Send device-to-cloud message
        
        Args:
            operation_type: Type of operation (SYNC, ADD, DELETE, OTHER)
            payload: Message payload dictionary
        """
        if not self.is_connected:
            print("Device not connected")
            return False
        
        topic = f"device/{self.device_id}/data"
        
        # Create message envelope
        message = {
            'payload': payload,
            'device_id': self.device_id,
            'device_type': self.device_type,
            'user_id': self.user_id,
            'operation_type': operation_type,
            'timestamp': int(time.time())
        }
        
        try:
            message_json = json.dumps(message)
            self.client.publish(topic, message_json, 1)
            print(f"[D2C] Sent {operation_type} message to {topic}")
            return True
        except Exception as e:
            print(f"Failed to send message: {str(e)}")
            return False
    
    def sync_data(self):
        """Request data sync from cloud"""
        payload = {
            "ScenarioUser": {},
            "ScenarioSquare": {}
        }
        return self.send_message("SYNC", payload)
    
    def add_scenario(self, scenario_data):
        """
        Add new scenario
        
        Args:
            scenario_data: Scenario data dictionary
        """
        payload = {
            "ScenarioUser": {
                "content": [scenario_data]
            }
        }
        return self.send_message("ADD", payload)
    
    def delete_scenario(self, scenario_ids):
        """
        Delete scenarios
        
        Args:
            scenario_ids: List of scenario IDs to delete
        """
        payload = {
            "ScenarioUser": {
                "deletedID": scenario_ids
            }
        }
        return self.send_message("DELETE", payload)
    
    def add_square_scenario(self, square_id):
        """
        Request square scenario from marketplace
        
        Args:
            square_id: ID of square scenario to add
        """
        payload = {
            "ScenarioUser": {},
            "ScenarioSquare": {
                "addID": square_id
            }
        }
        return self.send_message("OTHER", payload)


def main():
    parser = argparse.ArgumentParser(description='AWS IoT Device Simulator')
    parser.add_argument('--device-id', required=True, help='Device ID (e.g., car, phone)')
    parser.add_argument('--device-type', required=True, choices=['CAR', 'PHONE'], help='Device type')
    parser.add_argument('--user-id', required=True, help='User ID')
    parser.add_argument('--endpoint', required=True, help='AWS IoT Core endpoint')
    parser.add_argument('--cert', required=True, help='Path to device certificate')
    parser.add_argument('--key', required=True, help='Path to private key')
    parser.add_argument('--ca', required=True, help='Path to CA certificate')
    parser.add_argument('--operation', choices=['sync', 'add', 'delete', 'other'], 
                       default='sync', help='Operation to perform')
    
    args = parser.parse_args()
    
    # Create device simulator
    device = IoTDeviceSimulator(
        args.device_id,
        args.device_type,
        args.user_id,
        args.endpoint,
        args.cert,
        args.key,
        args.ca
    )
    
    # Connect to AWS IoT Core
    if not device.connect():
        print("Failed to connect")
        return
    
    try:
        # Perform requested operation
        if args.operation == 'sync':
            print("\nRequesting data sync...")
            device.sync_data()
        elif args.operation == 'add':
            print("\nAdding test scenario...")
            test_scenario = {
                'id': int(time.time()),
                'name': 'Test Scenario',
                'description': 'Test scenario from simulator',
                'data': 'test data'
            }
            device.add_scenario(test_scenario)
        elif args.operation == 'delete':
            print("\nDeleting test scenario...")
            device.delete_scenario(['1234', '5678'])
        elif args.operation == 'other':
            print("\nRequesting square scenario...")
            device.add_square_scenario('1000')
        
        # Keep alive to receive messages
        print("\nWaiting for cloud messages... (Press Ctrl+C to exit)")
        while True:
            time.sleep(1)
    
    except KeyboardInterrupt:
        print("\nStopping device simulator...")
    finally:
        device.disconnect()


if __name__ == '__main__':
    main()
