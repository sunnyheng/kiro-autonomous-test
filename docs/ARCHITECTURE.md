# AWS IoT Backend Architecture

## Overview

This document describes the AWS implementation of the IoT Backend system, migrated from Azure. The system enables bidirectional communication between IoT devices (cars and phones) and cloud services for scenario data management.

## Original Azure Architecture

### Azure Services Used
1. **Azure IoT Hub** - Device management and messaging
2. **Azure Event Hub** (built-in to IoT Hub) - Message ingestion from devices
3. **Azure Blob Storage** - Persistent storage for scenario data
4. **MongoDB** - User data, device associations, and metadata

### Key Components
- **phone_car_cloud_end.py** - Event Hub consumer that processes device messages
- **cloud_operation.py** - Business logic for different operations
- **blob_operation.py** - Azure Blob Storage interface
- **mongo_utils.py** - MongoDB operations
- **iot_hub_cloud_service.py** - Cloud-to-device messaging

## AWS Architecture

### AWS Services Mapping

| Azure Service | AWS Equivalent | Purpose |
|--------------|----------------|---------|
| Azure IoT Hub | AWS IoT Core | Device connectivity, authentication, and messaging |
| Azure Event Hub | AWS IoT Rules Engine | Message routing and processing |
| Azure Blob Storage | Amazon S3 | Scenario data storage |
| MongoDB | Amazon DynamoDB | User data and metadata |
| Azure Functions (implied) | AWS Lambda | Event-driven processing |

### Architecture Diagram

```
┌─────────────────┐
│  IoT Devices    │
│  (Car/Phone)    │
└────────┬────────┘
         │ MQTT
         ↓
┌─────────────────────────────────────────────┐
│         AWS IoT Core                        │
│  - Device Registry                          │
│  - Certificate Authentication               │
│  - Device Shadow                            │
│  - MQTT Broker                             │
└────────┬────────────────────────────────────┘
         │
         ↓ IoT Rule
┌─────────────────────────────────────────────┐
│    Lambda: IoT Message Processor            │
│  - Device message routing                   │
│  - Operation handling (SYNC/ADD/DELETE)     │
│  - Business logic                           │
└──┬──────────────┬──────────────┬───────────┘
   │              │              │
   ↓              ↓              ↓
┌──────┐    ┌─────────┐    ┌────────────┐
│  S3  │    │DynamoDB │    │ IoT Core   │
│Bucket│    │ Tables  │    │(Publish C2D)│
└──────┘    └─────────┘    └────────────┘
             ├─ Users
             ├─ Deleted Messages
             ├─ Square Buy
             └─ Square Count
```

### Data Flow

#### Device-to-Cloud (D2C) Message Flow
1. Device publishes message to `device/{device_id}/data` topic
2. AWS IoT Rule captures message
3. Lambda function invoked with message payload
4. Lambda processes operation (ADD/SYNC/DELETE/OTHER)
5. Data stored in S3 and/or DynamoDB
6. Cloud-to-device notifications sent to other devices

#### Cloud-to-Device (C2D) Message Flow
1. Lambda publishes to `device/{device_id}/commands` topic
2. Device receives message via MQTT subscription
3. Device processes command and updates local state

## Component Details

### 1. AWS IoT Core

**Purpose**: Device connectivity and message routing

**Configuration**:
- Devices authenticate using X.509 certificates
- Each device has a Thing representing it in IoT Core
- Device Shadow tracks connection state and metadata
- MQTT topics:
  - `device/{device_id}/data` - D2C messages
  - `device/{device_id}/commands` - C2D messages

**Security**:
- Certificate-based authentication
- IoT Policies control device permissions
- TLS encryption for all communications

### 2. Lambda Function: IoT Message Processor

**Purpose**: Process incoming device messages and execute business logic

**Trigger**: AWS IoT Rule on `device/+/data` topic

**Operations Supported**:
- **SYNC**: Device requests all scenario data from cloud
- **ADD**: Device uploads new scenario data
- **DELETE**: Device deletes scenario data
- **OTHER**: Special operations (e.g., marketplace scenarios)

**Environment Variables**:
- `S3_BUCKET_NAME` - S3 bucket for scenario data
- `DYNAMODB_TABLE_USER` - User data table
- `DYNAMODB_TABLE_DELETED` - Deleted messages table
- `DYNAMODB_TABLE_SQUARE_BUY` - Square purchase tracking
- `DYNAMODB_TABLE_SQUARE_COUNT` - Square purchase counts

### 3. Amazon S3

**Purpose**: Persistent storage for scenario data

**Structure**:
```
bucket-name/
├── scenario-user/
│   ├── {scenario_id_1}
│   ├── {scenario_id_2}
│   └── ...
└── scenario-square/
    ├── {square_id_1}
    ├── {square_id_2}
    └── ...
```

**Features**:
- Versioning enabled for data recovery
- Server-side encryption (AES-256)
- Lifecycle policies for old versions

### 4. Amazon DynamoDB

**Purpose**: User metadata and operational data

**Tables**:

#### Users Table
- **Primary Key**: `user_id` (String)
- **Attributes**: `car` (List), `phone` (List)
- **Purpose**: Maps users to their devices

#### Deleted Messages Table
- **Primary Key**: `user_id` (String), `device_id` (String)
- **Attributes**: `deleted_id` (List), `ttl` (Number)
- **Purpose**: Tracks deleted scenarios for offline devices
- **TTL**: Automatically removes old entries

#### Square Buy Table
- **Primary Key**: `user_id` (String)
- **Attributes**: `square_ids` (List), `is_bought` (Boolean)
- **Purpose**: Tracks user's purchased marketplace scenarios

#### Square Count Table
- **Primary Key**: `square_id` (String)
- **Attributes**: `count` (Number)
- **Purpose**: Tracks download/purchase count for marketplace scenarios

## Message Protocol

### Device Message Format

**D2C Message** (Device to Cloud):
```json
{
  "payload": {
    "ScenarioUser": {
      "content": [...],
      "deletedID": [...]
    },
    "ScenarioSquare": {
      "addID": "1000"
    }
  },
  "device_id": "car123",
  "device_type": "CAR",
  "user_id": "user123",
  "operation_type": "ADD",
  "timestamp": 1234567890
}
```

**C2D Message** (Cloud to Device):
```json
{
  "message": "{\"ScenarioUser\": {...}, \"ScenarioSquare\": {...}}",
  "properties": {
    "expiryTimeUtc": 1234567890000,
    "contentType": "application/json",
    "operation_type": "SYNC",
    "currentTime": 1234567890
  }
}
```

### Operation Types

#### SYNC Operation
- **Initiated by**: Device
- **Purpose**: Synchronize local data with cloud
- **Flow**:
  1. Device sends SYNC request
  2. Cloud retrieves all scenarios from S3
  3. Cloud includes any pending delete notifications
  4. Cloud sends complete data set to device
  5. Cloud clears deleted message queue for device

#### ADD Operation
- **Initiated by**: Device
- **Purpose**: Upload new or updated scenario
- **Flow**:
  1. Device sends scenario data
  2. Cloud stores in S3
  3. Cloud notifies other user devices (phone/car)
  4. Other devices update local cache

#### DELETE Operation
- **Initiated by**: Device
- **Purpose**: Remove scenario from cloud
- **Flow**:
  1. Device sends delete request with scenario IDs
  2. Cloud removes from S3
  3. Cloud notifies all user devices
  4. If device offline, delete notification queued in DynamoDB
  5. Offline device receives notification on next SYNC

#### OTHER Operation
- **Initiated by**: Device
- **Purpose**: Add marketplace scenario
- **Flow**:
  1. Device requests square scenario by ID
  2. Cloud retrieves from S3
  3. Cloud updates purchase tracking
  4. Cloud sends scenario to all user devices

## Security

### Authentication
- Devices use X.509 certificates for authentication
- Certificates managed through AWS IoT Core
- Certificate rotation supported

### Authorization
- IoT Policies control device permissions
- Lambda execution role has minimal required permissions
- S3 bucket blocks public access

### Encryption
- TLS 1.2+ for device communication
- S3 server-side encryption at rest
- DynamoDB encryption at rest

### Best Practices
- Use AWS Secrets Manager for sensitive configuration
- Enable CloudWatch Logs for audit trail
- Implement device certificate revocation process
- Use VPC endpoints for Lambda (optional)

## Monitoring and Logging

### CloudWatch Metrics
- Lambda invocations and errors
- IoT message rate
- DynamoDB read/write capacity
- S3 operations

### CloudWatch Logs
- Lambda execution logs
- IoT Rule errors
- Device connection events

### Alarms
- Lambda error rate threshold
- DynamoDB throttling
- IoT disconnection rate

## Scalability

### Current Design
- Lambda: Concurrent executions up to account limit
- DynamoDB: On-demand capacity mode
- S3: Unlimited storage
- IoT Core: Scales to millions of devices

### Optimization Strategies
1. **Batch Processing**: Group operations when possible
2. **Caching**: Use device shadow for state
3. **Compression**: Compress large payloads
4. **Partitioning**: Use consistent hashing for user distribution

## Cost Optimization

### Cost Factors
- Lambda invocations and duration
- IoT Core messages (charged per million)
- DynamoDB read/write requests
- S3 storage and requests
- Data transfer

### Optimization Tips
1. Use S3 Intelligent-Tiering for infrequent scenarios
2. Implement message batching to reduce IoT Core costs
3. Use DynamoDB on-demand for variable workloads
4. Enable S3 lifecycle policies to delete old versions
5. Optimize Lambda memory and timeout settings

## Disaster Recovery

### Backup Strategy
- S3: Versioning enabled, cross-region replication optional
- DynamoDB: Point-in-time recovery enabled
- IoT Core: Thing registry backed up via SDK

### Recovery Procedures
1. S3: Restore from version history
2. DynamoDB: Restore to specific point in time
3. Lambda: Redeploy from source control
4. IoT Core: Recreate things from backup

## Migration Notes from Azure

### Key Differences
1. **Event Processing**: Azure Event Hub consumer replaced with IoT Rule + Lambda
2. **Connection State**: Device Shadow instead of IoT Hub device registry
3. **Message Queue**: DynamoDB TTL instead of explicit message expiry
4. **Storage**: S3 objects instead of Azure Blobs

### Migration Checklist
- [ ] Export user data from MongoDB to DynamoDB
- [ ] Copy scenario blobs from Azure Storage to S3
- [ ] Provision IoT certificates for all devices
- [ ] Update device firmware with AWS IoT SDK
- [ ] Test all operation types end-to-end
- [ ] Monitor for errors during cutover
- [ ] Keep Azure environment as backup initially

### Breaking Changes
- Device connection strings change completely
- MQTT topic structure different
- Message envelope format adjusted
- Certificate-based auth instead of SAS tokens
