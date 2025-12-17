# Azure IoT Backend - Analysis and Documentation

## Overview

This document provides a comprehensive analysis of the original Azure IoT Backend implementation, which served as the basis for the AWS migration.

## Repository Information

- **Repository**: AzureIoTBackend
- **Owner**: sunnyheng
- **Language**: Python
- **Primary Purpose**: IoT device communication and scenario data management

## Architecture Analysis

### Azure Services Used

#### 1. Azure IoT Hub
- **Purpose**: Device connectivity and bidirectional messaging
- **Features Used**:
  - Device registration and management
  - Device-to-Cloud (D2C) messaging
  - Cloud-to-Device (C2D) messaging
  - Connection state tracking
  - Message expiration and queue management
  - Device connection strings (SAS token authentication)

**Connection String Format**:
```
HostName=issec-dev.azure-devices.net;SharedAccessKeyName=iothubowner;SharedAccessKey=...
```

#### 2. Azure Event Hub (Built-in to IoT Hub)
- **Purpose**: Message ingestion and processing
- **Features Used**:
  - Event Hub endpoint built into IoT Hub
  - Consumer groups for message consumption
  - Partition-based message distribution
  - Checkpoint management for reliable processing

**Connection String Format**:
```
Endpoint=sb://iothub-ns-issec-dev-....servicebus.windows.net/;
SharedAccessKeyName=iothubowner;SharedAccessKey=...;EntityPath=issec-dev
```

#### 3. Azure Blob Storage
- **Purpose**: Persistent storage for scenario data
- **Containers Used**:
  - `scenaroiuser` (typo in original): User-created scenarios
  - `scenariosquare`: Marketplace scenarios

**Connection String Format**:
```
DefaultEndpointsProtocol=https;AccountName=issecstorage;
AccountKey=...;EndpointSuffix=core.windows.net
```

#### 4. MongoDB
- **Purpose**: Metadata storage
- **Database**: `scenario_db`
- **Collections**:
  - `user`: User data and device associations
  - `resend_message`: Deleted message tracking for offline devices
  - `square_buy`: User purchase tracking for marketplace scenarios
  - `square_count`: Download count for marketplace scenarios
- **Host**: `127.0.0.1:27017` (localhost)

### System Components

#### 1. Event Hub Consumer (`phone_car_cloud_end.py`)

**Purpose**: Continuously listens for device messages and triggers processing

**Key Features**:
- Multi-threaded event consumption
- Batch event processing
- Checkpoint management for reliability
- Thread locking for concurrent safety
- Error handling and logging

**Code Structure**:
```python
class ConnThread(threading.Thread):
    - Manages EventHub consumer client
    - Processes events in batches
    - Updates checkpoints
    - Handles errors

def on_event_batch(partition_context, events):
    - Processes each event
    - Calls action_by_received()
    - Thread-safe with locks

def on_error(partition_context, error):
    - Error handler for EventHub errors
```

**Threading Model**:
- Uses threading.Lock for synchronization
- Single thread per consumer group
- Processes events sequentially within batch

#### 2. Cloud Operations (`cloud_operation.py`)

**Purpose**: Core business logic for handling different operation types

**Main Entry Point**:
```python
def action_by_received(event):
    - Extracts event properties (user_id, device_type, operation_type)
    - Initializes clients (IoT Hub, Blob, MongoDB)
    - Routes to operation handlers
```

**Operation Handlers**:

**ADD Operation** (`add_data`):
- Saves scenario data to Azure Blob Storage
- Sends notification to other user devices
- Maintains data consistency

**SYNC Operation** (`fetch_data`):
- Retrieves all scenarios from Blob Storage
- Includes pending delete notifications from MongoDB
- Sends complete data to requesting device
- Clears delete notification queue

**DELETE Operation** (`delete_data`):
- Deletes scenarios from Blob Storage
- Notifies all user devices
- Stores notification for offline devices in MongoDB

**OTHER Operation** (`other_data`):
- Handles marketplace scenario requests
- Updates purchase tracking
- Increments buy counter
- Sends scenario to all devices

**Helper Functions**:
- `get_whole_message()`: Assembles complete sync response
- `convert_scenario_message()`: Converts blob data to message format
- `get_buy_and_count_info()`: Retrieves purchase metadata
- `save_str_to_blobs()`: Stores scenarios in blob storage

#### 3. IoT Hub Cloud Service (`iot_hub_cloud_service.py`)

**Purpose**: Interface for Cloud-to-Device messaging

**Key Class**:
```python
class IoTHubManager:
    - Manages IoT Hub registry client
    - Sends C2D messages
    - Checks device connection state
    - Purges message queues
```

**Functions**:
- `iot_send_message()`: Send C2D message with properties
- `get_device_info()`: Get device connection state
- `purge_queue_message()`: Clear C2D message queue
- `generate_props()`: Create message properties with expiration
- `check_and_send_c2d_message()`: Check connection and send if online

**Message Properties**:
```python
{
    'expiryTimeUtc': timestamp_ms,  # Message expiration
    'contentType': 'application/json',
    'operation_type': 'ADD|SYNC|DELETE|OTHER',
    'currentTime': timestamp_s
}
```

**Device State Checking**:
- Checks `connection_state` field ("Connected" or "Disconnected")
- Monitors `cloud_to_device_message_count`
- Tracks `last_activity_time`
- Purges queue if disconnected and count > 20

#### 4. Blob Operations (`blob_operation.py`)

**Purpose**: Azure Blob Storage interface

**Key Class**:
```python
class BlobService:
    - Manages BlobServiceClient
    - CRUD operations for blobs
```

**Functions**:
- `save_data()`: Upload blob with overwrite
- `delete_data()`: Delete blob by name
- `list_data_blobs()`: List blobs in container
- `download_data_blobs()`: Download blob content
- `list_data()`: List and download all blobs as JSON

**Error Handling**:
- Handles `ResourceNotFoundError` for missing blobs
- Continues delete operation even if blob not found (cache scenario)

#### 5. MongoDB Utilities (`mongo_utils.py`)

**Purpose**: MongoDB operations for metadata

**Key Class**:
```python
class MongoDBClient:
    - Manages pymongo.MongoClient
    - CRUD operations for collections
```

**Functions**:
- `update_delete_id()`: Store deleted IDs for offline devices
- `get_is_bought()`: Check if user purchased scenario
- `update_is_bought()`: Mark scenario as purchased
- `get_buy_count()`: Get purchase count
- `update_buy_count()`: Increment purchase count
- `get_mongo_client()`: Factory function for client

**Data Structures**:

User Collection:
```python
{
    "user_id": "12345",
    "car": ["car123"],
    "phone": ["phone456"],
    "hub_conn_str": "HostName=..."
}
```

Deleted Messages Collection:
```python
{
    "user_id": "12345",
    "device_id": "car123",
    "deleted_id": ["1001", "1002"]
}
```

Square Buy Collection:
```python
{
    "user_id": "12345",
    "square_ids": ["2001", "2002"],
    "is_bought": true
}
```

Square Count Collection:
```python
{
    "square_id": "2001",
    "count": 150
}
```

#### 6. Data Model (`data_model.py`)

**Purpose**: Define message data structure

**Key Class**:
```python
class DataModel:
    - content: List of scenarios
    - deletedID: List of deleted IDs
```

**Function**:
```python
def convert_data_model(content_list, deleted_id_list, scenario_type):
    - Converts lists to DataModel
    - Returns {scenario_type: DataModel.__dict__}
```

#### 7. Device Connection Info (`iot_hub_conn_info.py`)

**Purpose**: Manage user and device associations

**Key Class**:
```python
class IoTHubConnInfo:
    - user_id, device_type, device_id, operation_type
    - conn_str: IoT Hub connection string
    - car_list, phone_list: Associated devices
```

**Functions**:
- `get_result_by_user_id()`: Load user data from MongoDB
- `parse_record()`: Extract device lists and connection string

### Message Flow

#### Device-to-Cloud Flow

1. **Device Publishes Message**:
   - Uses Azure IoT Device SDK
   - Connection string with SAS token
   - Message includes correlation_id (user_id)
   - Custom properties: DEVICE_TYPE, OPERATION_TYPE

2. **IoT Hub Receives Message**:
   - Authenticates device via SAS token
   - Routes to built-in Event Hub endpoint
   - Adds system properties (device_id, enqueued_time)

3. **Event Hub Consumer Processes**:
   - `phone_car_cloud_end.py` receives event
   - Extracts message body and properties
   - Calls `action_by_received(event)`

4. **Cloud Operation Executes**:
   - `cloud_operation.py` handles operation
   - Interacts with Blob Storage and MongoDB
   - Generates C2D messages if needed

5. **Response Sent (if applicable)**:
   - IoT Hub Manager sends C2D message
   - Device receives via IoT Device SDK

#### Cloud-to-Device Flow

1. **Cloud Prepares Message**:
   - Creates JSON payload
   - Adds message properties (expiration, type)

2. **IoT Hub Manager Sends**:
   - Checks device connection state
   - Sends via `send_c2d_message()`
   - Message queued if device offline

3. **Device Receives**:
   - IoT Device SDK callback triggered
   - Message parsed and processed
   - Local cache updated

### Security Model

#### Authentication

**Device Authentication**:
- Shared Access Signature (SAS) tokens
- Device connection strings with embedded keys
- Token expiration supported

**Service Authentication**:
- IoT Hub owner shared access key
- Full permissions for device management and messaging

#### Authorization

**Device Permissions**:
- Implicit in connection string
- All authenticated devices can publish

**Service Permissions**:
- Owner key grants full access
- Can manage devices, send C2D, query registry

#### Encryption

**In Transit**:
- TLS for device connections
- HTTPS for blob storage
- Encrypted Event Hub connections

**At Rest**:
- Azure Blob Storage encryption
- MongoDB encryption (depends on deployment)

### Data Model

#### Scenario Types

**User Scenarios** (`ScenarioUser`):
- User-created content
- Stored in `scenaroiuser` container
- Blob name = scenario ID
- Can be added, synced, deleted

**Square Scenarios** (`ScenarioSquare`):
- Marketplace content
- Stored in `scenariosquare` container
- Includes purchase tracking
- Read-only for users (no delete)

#### Message Structure

**Generic Format**:
```json
{
  "ScenarioUser": {
    "content": [...],
    "deletedID": [...]
  },
  "ScenarioSquare": {
    "content": [...],
    "addID": "string"
  }
}
```

**Scenario Object**:
```json
{
  "id": 1001,
  "name": "Scenario Name",
  "description": "Description",
  "data": "..."
}
```

**Square Scenario Additions**:
```json
{
  "userBought": true,
  "buyCount": 150
}
```

### Configuration

#### Connection Strings (from `connction_string.py`)

**IoT Hub**:
- `IOTHUB_PHONE_CONN`: Phone device hub connection
- `IOTHUB_CAR_CONN`: Car device hub connection
- Note: Both use same hub in current implementation

**Event Hub**:
- `CONN_EVENT_HUB`: Built-in Event Hub endpoint
- `CONSUMER_GROUP`: "$Default"

**Blob Storage**:
- `BLOB_CONN_STR`: Storage account connection string
- `SCENARIO_USER`: "scenaroiuser" (container name)
- `SCENARIO_SQUARE`: "scenariosquare" (container name)

**MongoDB**:
- Hardcoded to `localhost:27017`
- Database: "scenario_db"

### Logging

**Log Configuration** (`iot_log.py`):
- File-based logging
- Path: `D:\IoT_project\server\log`
- Rotation: 5 MB per file, 10 backups
- Format: `[timestamp] - [level] - message`
- Levels: DEBUG, INFO, WARNING, ERROR

**Logged Events**:
- Event reception from devices
- Operation processing
- Error conditions
- Device state changes
- Blob operations
- MongoDB operations

### Test Scripts

#### Device Simulator (`test_d2c_device_send_ok.py`)

**Purpose**: Simulate IoT device sending messages

**Features**:
- Uses Azure IoT Device SDK
- Sends D2C messages
- Configurable message content
- Connection string authentication

**Usage**:
```python
client = IoTHubDeviceClient.create_from_connection_string(CONNECTION_STRING)
message = Message(json.dumps(payload))
client.send_message(message)
```

#### Cloud Message Sender (`send_data_to_iot.py`)

**Purpose**: Test C2D messaging from cloud

**Features**:
- Uses IoT Hub Registry Manager
- Sends C2D messages to specific device
- Can set message properties
- Can purge message queue

### Limitations and Issues

#### Identified Issues

1. **Hardcoded Paths**:
   - Log path hardcoded to Windows path
   - Not portable to Linux/Mac

2. **Security**:
   - Connection strings in source code
   - Should use environment variables or key vault

3. **Error Handling**:
   - Some operations silently fail
   - Limited retry logic

4. **Scalability**:
   - Single MongoDB instance
   - No horizontal scaling
   - Thread-based (not process-based)

5. **Configuration**:
   - No configuration file
   - Environment-specific values hardcoded

6. **Testing**:
   - Limited unit tests
   - No integration test suite

7. **Documentation**:
   - Minimal inline documentation
   - Chinese comments mixed with English code

#### Azure-Specific Limitations

1. **Event Hub Consumer**:
   - Single consumer group
   - No load balancing across instances
   - Checkpoint stored in Azure Storage (not shown)

2. **IoT Hub**:
   - All devices use owner key (overprivileged)
   - No device-specific policies
   - SAS tokens could expire

3. **Blob Storage**:
   - No versioning enabled
   - No lifecycle policies
   - No CDN for frequently accessed content

4. **MongoDB**:
   - No replication
   - No backup strategy
   - Single point of failure

## Key Insights for AWS Migration

### What Works Well

1. **Clean Separation of Concerns**:
   - Business logic separate from infrastructure
   - Modular design easy to port

2. **Operation-Based Design**:
   - Clear operation types (SYNC, ADD, DELETE, OTHER)
   - Easy to extend with new operations

3. **Offline Support**:
   - Graceful handling of offline devices
   - Message queuing for later delivery

4. **Multi-Device Support**:
   - Flexible device associations
   - Automatic synchronization

### Migration Considerations

1. **Authentication Change**:
   - Azure SAS tokens → AWS X.509 certificates
   - Connection string format completely different

2. **Message Routing**:
   - Azure Event Hub consumer → AWS IoT Rule + Lambda
   - Batch processing → Event-driven processing

3. **Storage Model**:
   - Azure Blob → S3 (similar, easy migration)
   - Blob names remain unchanged

4. **Database**:
   - MongoDB → DynamoDB (schema redesign needed)
   - Document model → Key-value model

5. **Connection State**:
   - Azure device registry → AWS Device Shadow
   - Different APIs, same functionality

6. **Message Expiration**:
   - Azure native support → DynamoDB TTL
   - Different implementation, same result

### Improvements in AWS Version

1. **Serverless Architecture**:
   - No server management
   - Automatic scaling
   - Pay-per-use pricing

2. **Better Security**:
   - Certificate-based authentication
   - Fine-grained IAM policies
   - No hardcoded credentials

3. **Improved Monitoring**:
   - CloudWatch metrics and logs
   - Built-in alarms
   - Distributed tracing with X-Ray

4. **High Availability**:
   - Multi-AZ deployment automatic
   - No single points of failure
   - Automatic failover

5. **Configuration Management**:
   - Environment variables
   - AWS Systems Manager Parameter Store
   - Secrets Manager for sensitive data

## Conclusion

The Azure IoT Backend is a well-structured system with clear separation of concerns and good support for core IoT scenarios. The migration to AWS leverages managed services to improve scalability, reliability, and security while maintaining the same functionality and user experience.

The key changes involve adapting to AWS service paradigms (serverless Lambda vs. always-on consumer, DynamoDB vs. MongoDB, IoT Core vs. IoT Hub) while preserving the business logic and operation flow that makes the system work effectively.
