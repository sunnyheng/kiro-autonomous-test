# AWS IoT Backend - Migration from Azure

This repository contains the AWS implementation of the IoT Backend system, migrated from the Azure IoT Hub backend. The system enables bidirectional communication between IoT devices (cars and phones) and cloud services for scenario data management.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Features](#features)
- [Migration Summary](#migration-summary)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## Overview

This project is a complete AWS implementation of an IoT backend system that was originally built on Azure. The system manages bidirectional communication between IoT devices (vehicles and mobile phones) and cloud services, handling scenario data synchronization, user-generated content, and marketplace scenarios.

### Original System (Azure)
The original Azure IoT Backend system used Azure IoT Hub for device connectivity, Azure Blob Storage for data persistence, and MongoDB for metadata. It supported operations like data synchronization, adding/deleting scenarios, and marketplace integrations.

### Current System (AWS)
The AWS implementation uses AWS IoT Core for device management, Amazon S3 for data storage, and Amazon DynamoDB for metadata. The core functionality remains identical while leveraging AWS-native services for improved scalability and performance.

## Architecture

### High-Level Architecture

```
IoT Devices (Car/Phone)
        ↓ MQTT over TLS
    AWS IoT Core
        ↓ IoT Rules Engine
    AWS Lambda (Message Processor)
        ↓
    ┌─────┴─────┬──────────┐
    ↓           ↓          ↓
Amazon S3   DynamoDB   IoT Core (C2D)
```

### Service Mapping

| Azure Service | AWS Equivalent | Purpose |
|--------------|----------------|---------|
| Azure IoT Hub | AWS IoT Core | Device connectivity and messaging |
| Azure Event Hub | AWS IoT Rules | Message routing and ingestion |
| Azure Blob Storage | Amazon S3 | Scenario data storage |
| MongoDB | Amazon DynamoDB | User and metadata storage |
| Azure Functions | AWS Lambda | Event processing |

For detailed architecture information, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Features

### Core Functionality
- ✅ **Device-to-Cloud (D2C) Messaging**: Devices send telemetry and commands to cloud
- ✅ **Cloud-to-Device (C2D) Messaging**: Cloud sends commands and data to devices
- ✅ **Data Synchronization**: Automatic sync between devices and cloud
- ✅ **Scenario Management**: Create, update, delete user scenarios
- ✅ **Marketplace Integration**: Download and manage marketplace scenarios
- ✅ **Multi-Device Support**: Support for multiple devices per user (car + phone)
- ✅ **Offline Support**: Queue messages for offline devices

### Operations Supported

#### SYNC Operation
Synchronizes all scenario data from cloud to device
- Retrieves user-created scenarios
- Retrieves marketplace scenarios
- Includes deleted scenario notifications
- Updates device with latest data

#### ADD Operation
Adds or updates scenario data
- Stores scenario in S3
- Notifies other user devices
- Maintains data consistency

#### DELETE Operation
Removes scenario data
- Deletes from S3
- Notifies all user devices
- Queues notification for offline devices

#### OTHER Operation
Special operations like marketplace scenarios
- Downloads marketplace scenarios
- Updates purchase tracking
- Increments download counters

## Migration Summary

### What Changed
1. **Device Authentication**: Certificate-based instead of SAS tokens
2. **Message Routing**: IoT Rules + Lambda instead of Event Hub consumer
3. **Storage**: S3 objects instead of Azure Blobs
4. **Database**: DynamoDB instead of MongoDB
5. **Connection State**: Device Shadow instead of device registry

### What Stayed the Same
1. **Message Protocol**: JSON message format maintained
2. **Operation Types**: SYNC, ADD, DELETE, OTHER operations unchanged
3. **Business Logic**: Core processing logic preserved
4. **Data Model**: Scenario structure remains identical

### Benefits of AWS Implementation
- **Scalability**: Better auto-scaling with Lambda and DynamoDB
- **Cost**: Pay-per-use pricing for most services
- **Integration**: Native integration with other AWS services
- **Monitoring**: Comprehensive CloudWatch monitoring
- **Security**: Fine-grained IAM policies and certificate management

## Quick Start

### Prerequisites
- AWS Account with appropriate permissions
- AWS CLI v2 configured
- Python 3.11+
- Git

### Installation

1. **Clone the repository**
```bash
git clone https://github.com/sunnyheng/kiro-autonomous-test.git
cd kiro-autonomous-test
```

2. **Set up environment**
```bash
export PROJECT_NAME=iot-backend
export ENVIRONMENT=dev
export AWS_REGION=us-east-1
```

3. **Deploy infrastructure**
```bash
cd infrastructure
aws cloudformation create-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --template-body file://cloudformation-template.yaml \
  --parameters \
    ParameterKey=ProjectName,ParameterValue=${PROJECT_NAME} \
    ParameterKey=Environment,ParameterValue=${ENVIRONMENT} \
  --capabilities CAPABILITY_NAMED_IAM
```

4. **Deploy Lambda function**
```bash
cd ../lambda-functions/iot-message-processor
./deploy.sh  # See docs/DEPLOYMENT.md for details
```

5. **Create IoT devices**
```bash
# See docs/DEPLOYMENT.md for detailed device setup
```

### Testing

Run the device simulator to test connectivity:

```bash
cd test-scripts
pip install -r requirements.txt

python device_simulator.py \
  --device-id car \
  --device-type CAR \
  --user-id user123 \
  --endpoint YOUR_IOT_ENDPOINT \
  --cert ../certs/car-certificate.pem.crt \
  --key ../certs/car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation sync
```

## Project Structure

```
kiro-autonomous-test/
├── lambda-functions/
│   └── iot-message-processor/     # Main Lambda function
│       ├── lambda_handler.py       # Entry point
│       ├── cloud_operation.py      # Business logic
│       └── requirements.txt        # Dependencies
├── models/
│   └── data_model.py              # Data models
├── utils/
│   ├── iot_core_manager.py        # IoT Core operations
│   ├── s3_operations.py           # S3 operations
│   ├── dynamodb_utils.py          # DynamoDB operations
│   └── iot_device_info.py         # Device info management
├── infrastructure/
│   └── cloudformation-template.yaml  # Infrastructure as Code
├── test-scripts/
│   ├── device_simulator.py        # Device simulator for testing
│   └── requirements.txt           # Test dependencies
├── config/
│   └── config.py                  # Configuration
├── docs/
│   ├── ARCHITECTURE.md            # Architecture documentation
│   ├── DEPLOYMENT.md              # Deployment guide
│   └── API.md                     # API documentation
└── README.md                      # This file
```

## Documentation

### Detailed Documentation
- **[Architecture Guide](docs/ARCHITECTURE.md)**: Comprehensive architecture overview, service mappings, data flow
- **[Deployment Guide](docs/DEPLOYMENT.md)**: Step-by-step deployment instructions, testing, troubleshooting
- **[API Documentation](docs/API.md)**: Message formats, operation details, examples

### Key Components

#### Lambda Functions
- **IoT Message Processor**: Processes incoming device messages and routes to appropriate handlers

#### Utilities
- **IoT Core Manager**: Manages device communication and shadows
- **S3 Operations**: Handles scenario data storage and retrieval
- **DynamoDB Utils**: Manages user data, deleted messages, purchase tracking
- **Device Info**: Manages device and user associations

#### Infrastructure
- **CloudFormation Template**: Defines all AWS resources (IoT Core, Lambda, S3, DynamoDB)
- **IAM Roles and Policies**: Secure access control

## Migration Guide

### For Existing Azure Deployments

1. **Data Export**: Export user data from MongoDB and scenarios from Azure Blob Storage
2. **Data Import**: Import data into DynamoDB and S3
3. **Device Update**: Update device firmware to use AWS IoT SDK
4. **Certificate Provisioning**: Generate and distribute X.509 certificates
5. **Testing**: Verify all operations work correctly
6. **Cutover**: Switch DNS/routing to AWS endpoint
7. **Monitor**: Watch CloudWatch metrics for issues

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for detailed migration steps.

## Development

### Local Testing

```bash
# Install dependencies
pip install -r lambda-functions/iot-message-processor/requirements.txt

# Run tests
python -m pytest tests/

# Local Lambda testing with SAM
sam local invoke IoTMessageProcessorFunction -e events/sample-event.json
```

### Adding New Features

1. Create feature branch
2. Implement changes in appropriate module
3. Update tests
4. Update documentation
5. Submit pull request

## Monitoring and Operations

### CloudWatch Metrics
- Lambda invocations and errors
- IoT message throughput
- DynamoDB capacity usage
- S3 operations

### CloudWatch Logs
- Lambda execution logs: `/aws/lambda/{function-name}`
- IoT Rule errors: `/aws/iot/rules/{rule-name}`

### Alarms
Set up CloudWatch alarms for:
- Lambda error rate > threshold
- IoT device disconnection rate
- DynamoDB throttling events

## Cost Estimation

### Monthly Cost Breakdown (Estimated for 1000 devices, 10 messages/day/device)
- **AWS IoT Core**: ~$50 (messaging + connectivity)
- **AWS Lambda**: ~$5 (invocations + compute)
- **Amazon S3**: ~$1 (storage + requests)
- **Amazon DynamoDB**: ~$2 (on-demand reads/writes)
- **Data Transfer**: ~$10 (depends on payload size)
- **CloudWatch**: ~$2 (logs + metrics)

**Total**: ~$70/month for 1000 devices

Costs scale linearly with device count and message frequency.

## Security

### Best Practices Implemented
- ✅ Certificate-based device authentication
- ✅ TLS 1.2+ for all communications
- ✅ S3 bucket encryption at rest
- ✅ DynamoDB encryption at rest
- ✅ IAM roles with least privilege
- ✅ No hardcoded credentials
- ✅ CloudTrail logging enabled

### Certificate Management
- Certificates generated via AWS IoT Core
- Automatic certificate rotation supported
- Certificate revocation list maintained

## Troubleshooting

### Common Issues

**Device cannot connect**
- Verify certificate is active
- Check IoT policy attached to certificate
- Verify endpoint URL is correct

**Messages not processed**
- Check IoT Rule is enabled
- Verify Lambda function is triggered
- Review CloudWatch logs

**Lambda timeout**
- Increase timeout in CloudFormation
- Optimize code execution
- Check external service latency

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#troubleshooting) for more troubleshooting tips.

## Contributing

Contributions are welcome! Please follow these steps:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Support

For issues and questions:
- Create an issue in GitHub
- Review existing documentation
- Check AWS IoT Core documentation

## Acknowledgments

- Original Azure implementation by the Azure IoT Backend team
- AWS migration and implementation by the Cloud Infrastructure team
- Based on Azure IoT Hub best practices and patterns

## Related Projects

- [AzureIoTBackend](https://github.com/sunnyheng/AzureIoTBackend) - Original Azure implementation
- AWS IoT Device SDK - Used by device firmware
- AWS SDK for Python (Boto3) - Used by backend services

---

**Version**: 1.0.0  
**Last Updated**: December 2024  
**Status**: Production Ready
