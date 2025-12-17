# API Documentation

## Overview

This document describes the message protocol and API for the AWS IoT Backend system.

## MQTT Topics

### Device-to-Cloud (D2C)

#### Topic: `device/{device_id}/data`

Devices publish messages to this topic to send data to the cloud.

**Permissions Required**: `iot:Publish`

**QoS**: 1 (At least once delivery)

**Example**: `device/car123/data`

### Cloud-to-Device (C2D)

#### Topic: `device/{device_id}/commands`

Devices subscribe to this topic to receive commands from the cloud.

**Permissions Required**: `iot:Subscribe`, `iot:Receive`

**QoS**: 1 (At least once delivery)

**Example**: `device/car123/commands`

## Message Formats

### D2C Message Structure

```json
{
  "payload": {
    "ScenarioUser": {
      "content": [...],
      "deletedID": [...]
    },
    "ScenarioSquare": {
      "addID": "string"
    }
  },
  "device_id": "string",
  "device_type": "CAR|PHONE",
  "user_id": "string",
  "operation_type": "SYNC|ADD|DELETE|OTHER",
  "timestamp": 1234567890
}
```

**Field Descriptions**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| payload | Object | Yes | Message payload with scenario data |
| device_id | String | Yes | Unique device identifier |
| device_type | String | Yes | Type of device: "CAR" or "PHONE" |
| user_id | String | Yes | User identifier |
| operation_type | String | Yes | Operation: "SYNC", "ADD", "DELETE", "OTHER" |
| timestamp | Number | Yes | Unix timestamp in seconds |

### C2D Message Structure

```json
{
  "message": "string (JSON)",
  "properties": {
    "expiryTimeUtc": 1234567890000,
    "contentType": "application/json",
    "operation_type": "string",
    "currentTime": 1234567890
  }
}
```

**Field Descriptions**:

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| message | String | Yes | JSON-encoded message payload |
| properties | Object | Yes | Message metadata |
| properties.expiryTimeUtc | Number | Yes | Message expiry timestamp (milliseconds) |
| properties.contentType | String | Yes | Content type (always "application/json") |
| properties.operation_type | String | Yes | Operation type |
| properties.currentTime | Number | Yes | Current timestamp (seconds) |

## Operations

### 1. SYNC Operation

Synchronize all scenario data from cloud to device.

#### Request (D2C)

```json
{
  "payload": {
    "ScenarioUser": {},
    "ScenarioSquare": {}
  },
  "device_id": "car123",
  "device_type": "CAR",
  "user_id": "user123",
  "operation_type": "SYNC",
  "timestamp": 1702800000
}
```

#### Response (C2D)

```json
{
  "message": "{\"ScenarioUser\": {\"content\": [...], \"deletedID\": [...]}, \"ScenarioSquare\": {\"content\": [...]}}",
  "properties": {
    "expiryTimeUtc": 1702800500000,
    "contentType": "application/json",
    "operation_type": "SYNC",
    "currentTime": 1702800000
  }
}
```

**Message Content Structure**:

```json
{
  "ScenarioUser": {
    "content": [
      {
        "id": 1001,
        "name": "My Scenario",
        "description": "User-created scenario",
        "data": "..."
      }
    ],
    "deletedID": ["1002", "1003"]
  },
  "ScenarioSquare": {
    "content": [
      {
        "id": 2001,
        "name": "Marketplace Scenario",
        "description": "Downloaded from marketplace",
        "data": "...",
        "userBought": true,
        "buyCount": 150
      }
    ],
    "deletedID": []
  }
}
```

**Behavior**:
1. Device sends SYNC request with empty payload
2. Cloud retrieves all scenarios from S3
3. Cloud includes any pending delete notifications
4. Cloud sends complete data set to device
5. Device updates local cache
6. Cloud clears deleted message queue for device

### 2. ADD Operation

Add or update scenario data.

#### Request (D2C)

```json
{
  "payload": {
    "ScenarioUser": {
      "content": [
        {
          "id": 1004,
          "name": "New Scenario",
          "description": "Newly created scenario",
          "data": "scenario content here"
        }
      ]
    }
  },
  "device_id": "car123",
  "device_type": "CAR",
  "user_id": "user123",
  "operation_type": "ADD",
  "timestamp": 1702800000
}
```

#### Response (C2D to other devices)

```json
{
  "message": "{\"ScenarioUser\": {\"content\": [{\"id\": 1004, ...}]}}",
  "properties": {
    "expiryTimeUtc": 1702800500000,
    "contentType": "application/json",
    "operation_type": "ADD",
    "currentTime": 1702800000
  }
}
```

**Behavior**:
1. Device sends scenario data
2. Cloud stores in S3 (key: `scenario-user/{id}`)
3. Cloud notifies other user devices (phone/car)
4. Other devices update local cache
5. No response sent to originating device

### 3. DELETE Operation

Delete scenario data.

#### Request (D2C)

```json
{
  "payload": {
    "ScenarioUser": {
      "deletedID": ["1004", "1005"]
    }
  },
  "device_id": "car123",
  "device_type": "CAR",
  "user_id": "user123",
  "operation_type": "DELETE",
  "timestamp": 1702800000
}
```

#### Response (C2D to all user devices)

```json
{
  "message": "{\"ScenarioUser\": {\"deletedID\": [\"1004\", \"1005\"]}}",
  "properties": {
    "expiryTimeUtc": 1702800500000,
    "contentType": "application/json",
    "operation_type": "DELETE",
    "currentTime": 1702800000
  }
}
```

**Behavior**:
1. Device sends list of scenario IDs to delete
2. Cloud deletes from S3
3. Cloud notifies all user devices
4. For offline devices, cloud stores delete notification in DynamoDB
5. Offline devices receive notification on next SYNC
6. All devices remove scenarios from local cache

### 4. OTHER Operation

Special operations, typically for marketplace scenarios.

#### Request (D2C)

```json
{
  "payload": {
    "ScenarioUser": {},
    "ScenarioSquare": {
      "addID": "2005"
    }
  },
  "device_id": "phone456",
  "device_type": "PHONE",
  "user_id": "user123",
  "operation_type": "OTHER",
  "timestamp": 1702800000
}
```

#### Response (C2D to all user devices)

```json
{
  "message": "{\"ScenarioUser\": {...}, \"ScenarioSquare\": {\"content\": [{\"id\": 2005, \"userBought\": true, \"buyCount\": 151}]}}",
  "properties": {
    "expiryTimeUtc": 1702800500000,
    "contentType": "application/json",
    "operation_type": "OTHER",
    "currentTime": 1702800000
  }
}
```

**Behavior**:
1. Device requests marketplace scenario by ID
2. Cloud retrieves scenario from S3 (key: `scenario-square/{id}`)
3. Cloud updates purchase tracking in DynamoDB:
   - Adds to user's purchased list
   - Increments global buy count
4. Cloud sends scenario with metadata to all user devices
5. Devices add scenario to local cache

## Data Models

### Scenario Object

```json
{
  "id": 1001,
  "name": "Scenario Name",
  "description": "Scenario description",
  "data": "Scenario content (format depends on application)"
}
```

### User Scenario (ScenarioUser)

User-created scenarios stored in S3 under `scenario-user/` prefix.

```json
{
  "ScenarioUser": {
    "content": [
      {
        "id": 1001,
        "name": "My Custom Scenario",
        "description": "Created by user",
        "data": "..."
      }
    ],
    "deletedID": ["1002", "1003"]
  }
}
```

### Square Scenario (ScenarioSquare)

Marketplace scenarios stored in S3 under `scenario-square/` prefix.

```json
{
  "ScenarioSquare": {
    "content": [
      {
        "id": 2001,
        "name": "Marketplace Scenario",
        "description": "From scenario marketplace",
        "data": "...",
        "userBought": true,
        "buyCount": 150
      }
    ],
    "deletedID": []
  }
}
```

**Additional Fields**:
- `userBought` (Boolean): Whether current user has purchased this scenario
- `buyCount` (Number): Total number of users who purchased this scenario

## DynamoDB Tables

### Users Table

**Table Name**: `iot-backend-users-{environment}`

**Primary Key**: `user_id` (String)

**Schema**:
```json
{
  "user_id": "user123",
  "car": ["car123", "car456"],
  "phone": ["phone789"]
}
```

### Deleted Messages Table

**Table Name**: `iot-backend-deleted-messages-{environment}`

**Primary Key**: `user_id` (String), `device_id` (String)

**Schema**:
```json
{
  "user_id": "user123",
  "device_id": "car123",
  "deleted_id": ["1004", "1005"],
  "ttl": 1702900000
}
```

**TTL**: Records automatically deleted after TTL timestamp

### Square Buy Table

**Table Name**: `iot-backend-square-buy-{environment}`

**Primary Key**: `user_id` (String)

**Schema**:
```json
{
  "user_id": "user123",
  "square_ids": ["2001", "2002", "2003"],
  "is_bought": true
}
```

### Square Count Table

**Table Name**: `iot-backend-square-count-{environment}`

**Primary Key**: `square_id` (String)

**Schema**:
```json
{
  "square_id": "2001",
  "count": 150
}
```

## Error Handling

### Device-Side Errors

**Connection Failure**:
- Retry with exponential backoff
- Maximum retry interval: 32 seconds
- Check certificate validity

**Message Send Failure**:
- Queue message locally
- Retry when connection restored
- Check topic permissions

**Message Timeout**:
- Default timeout: 5 seconds
- Increase timeout for large payloads
- Check network connectivity

### Cloud-Side Errors

**Lambda Timeout**:
- Default: 300 seconds
- Increase if processing large datasets
- Optimize code execution

**S3 Errors**:
- Retry with exponential backoff
- Check bucket permissions
- Verify object exists

**DynamoDB Errors**:
- Handle `ProvisionedThroughputExceededException`
- Implement retry with backoff
- Consider on-demand capacity mode

**IoT Core Errors**:
- Check device shadow permissions
- Verify topic format
- Review IoT policies

## Rate Limits

### AWS IoT Core
- **Connection Rate**: 500 connections/second
- **Message Size**: 128 KB maximum
- **Message Rate**: No hard limit, but consider cost
- **Subscriptions**: 50 per connection

### Lambda
- **Concurrent Executions**: 1000 (default limit)
- **Invocation Payload**: 6 MB (synchronous), 256 KB (asynchronous)

### DynamoDB
- **Item Size**: 400 KB maximum
- **Capacity**: Unlimited with on-demand mode
- **Throughput**: Auto-scales with on-demand

### S3
- **Object Size**: 5 TB maximum
- **PUT/POST/DELETE**: 3,500 requests/second per prefix
- **GET**: 5,500 requests/second per prefix

## Best Practices

### Message Design
1. Keep messages small (< 10 KB recommended)
2. Use QoS 1 for important messages
3. Implement message deduplication on device
4. Include timestamps for ordering

### Connection Management
1. Maintain persistent MQTT connection
2. Implement reconnection logic
3. Use device shadow for state synchronization
4. Handle connection state changes gracefully

### Data Synchronization
1. Request SYNC on connection/reconnection
2. Cache data locally on device
3. Implement conflict resolution strategy
4. Use incremental sync when possible

### Error Recovery
1. Implement retry logic with backoff
2. Log all errors for debugging
3. Queue operations when offline
4. Validate data before sending

### Security
1. Never hardcode credentials
2. Rotate certificates regularly
3. Use minimum required permissions
4. Validate all input data
5. Encrypt sensitive data

## Examples

### Example 1: Device Startup Sequence

```python
# 1. Connect to AWS IoT Core
client.connect()

# 2. Subscribe to command topic
client.subscribe("device/car123/commands", qos=1)

# 3. Request initial sync
sync_message = {
    "payload": {"ScenarioUser": {}, "ScenarioSquare": {}},
    "device_id": "car123",
    "device_type": "CAR",
    "user_id": "user123",
    "operation_type": "SYNC",
    "timestamp": int(time.time())
}
client.publish("device/car123/data", json.dumps(sync_message), qos=1)

# 4. Process sync response
# (handle in message callback)
```

### Example 2: Add New Scenario

```python
new_scenario = {
    "id": int(time.time()),
    "name": "Morning Commute",
    "description": "My daily route",
    "data": "route_data_here"
}

add_message = {
    "payload": {
        "ScenarioUser": {
            "content": [new_scenario]
        }
    },
    "device_id": "car123",
    "device_type": "CAR",
    "user_id": "user123",
    "operation_type": "ADD",
    "timestamp": int(time.time())
}

client.publish("device/car123/data", json.dumps(add_message), qos=1)
```

### Example 3: Delete Scenarios

```python
delete_message = {
    "payload": {
        "ScenarioUser": {
            "deletedID": ["1001", "1002"]
        }
    },
    "device_id": "car123",
    "device_type": "CAR",
    "user_id": "user123",
    "operation_type": "DELETE",
    "timestamp": int(time.time())
}

client.publish("device/car123/data", json.dumps(delete_message), qos=1)
```

### Example 4: Purchase Marketplace Scenario

```python
purchase_message = {
    "payload": {
        "ScenarioUser": {},
        "ScenarioSquare": {
            "addID": "2005"
        }
    },
    "device_id": "phone456",
    "device_type": "PHONE",
    "user_id": "user123",
    "operation_type": "OTHER",
    "timestamp": int(time.time())
}

client.publish("device/phone456/data", json.dumps(purchase_message), qos=1)
```

## Testing

### Test Tools
- **AWS IoT Core Test Client**: Web-based MQTT client in AWS Console
- **mosquitto_pub/sub**: Command-line MQTT tools
- **Device Simulator**: Python script provided in test-scripts/

### Test Scenarios

1. **Basic Connectivity**: Verify device can connect and disconnect
2. **Message Round-trip**: Send D2C message, verify Lambda execution
3. **SYNC Operation**: Request sync, verify response contains data
4. **ADD Operation**: Add scenario, verify S3 storage and notification
5. **DELETE Operation**: Delete scenario, verify S3 deletion and notification
6. **Offline Device**: Simulate offline device, verify message queuing
7. **Multi-Device**: Test with car and phone, verify synchronization
8. **Error Handling**: Test invalid messages, verify error handling

## Troubleshooting

### Common Issues

**Messages not received by Lambda**:
- Check IoT Rule SQL query
- Verify Lambda trigger configuration
- Review CloudWatch Logs for rule errors

**Device cannot publish**:
- Verify IoT Policy allows `iot:Publish`
- Check topic name matches policy
- Confirm certificate is active

**Data not syncing**:
- Check S3 bucket contents
- Verify DynamoDB user record exists
- Review Lambda execution logs

**High latency**:
- Check Lambda cold start times
- Verify DynamoDB capacity mode
- Review S3 request patterns

For more troubleshooting, see [DEPLOYMENT.md](DEPLOYMENT.md#troubleshooting).
