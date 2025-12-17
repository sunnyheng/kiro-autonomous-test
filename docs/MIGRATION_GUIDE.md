# Migration Guide: Azure IoT Backend to AWS

## Overview

This guide provides step-by-step instructions for migrating from the Azure IoT Hub backend to the AWS IoT Core implementation. The migration can be performed with minimal downtime using a phased approach.

## Table of Contents

- [Prerequisites](#prerequisites)
- [Migration Strategy](#migration-strategy)
- [Phase 1: Preparation](#phase-1-preparation)
- [Phase 2: Data Migration](#phase-2-data-migration)
- [Phase 3: Infrastructure Deployment](#phase-3-infrastructure-deployment)
- [Phase 4: Device Migration](#phase-4-device-migration)
- [Phase 5: Cutover](#phase-5-cutover)
- [Phase 6: Validation and Monitoring](#phase-6-validation-and-monitoring)
- [Rollback Procedures](#rollback-procedures)
- [Troubleshooting](#troubleshooting)

## Prerequisites

### Azure Environment
- [ ] Access to Azure Portal
- [ ] Azure CLI installed and configured
- [ ] Permissions to export data from:
  - Azure IoT Hub (device list)
  - Azure Blob Storage (scenario data)
  - MongoDB (user and metadata)

### AWS Environment
- [ ] AWS Account with admin access
- [ ] AWS CLI v2 installed and configured
- [ ] Sufficient service quotas:
  - IoT Core: 10,000+ things
  - Lambda: 1000 concurrent executions
  - DynamoDB: On-demand capacity
  - S3: Unlimited

### Tools
- [ ] Python 3.11+
- [ ] Git
- [ ] jq (JSON processor)
- [ ] MongoDB client tools (mongodump/mongorestore)
- [ ] Azure Storage Explorer or az CLI

## Migration Strategy

### Overview

The migration uses a **phased approach** to minimize downtime and risk:

1. **Preparation**: Set up AWS infrastructure
2. **Data Migration**: Copy data from Azure to AWS
3. **Parallel Running**: Run both systems simultaneously
4. **Device Migration**: Gradually move devices to AWS
5. **Cutover**: Switch all traffic to AWS
6. **Decommission**: Remove Azure resources

### Timeline

- **Total Duration**: 2-4 weeks
- **Active Migration Window**: 2-4 hours
- **Expected Downtime**: < 30 minutes per device

### Risk Mitigation

- Maintain Azure environment as backup during migration
- Test with subset of devices before full migration
- Keep rollback plan ready
- Monitor both environments during transition

## Phase 1: Preparation

### 1.1 Inventory Current Environment

```bash
# Azure IoT Hub devices
az iot hub device-identity list --hub-name issec-dev > azure-devices.json

# Count devices
cat azure-devices.json | jq 'length'

# Azure Blob containers
az storage container list \
  --connection-string "DefaultEndpointsProtocol=https;..." \
  --output table

# MongoDB collections
mongo scenario_db --eval "db.getCollectionNames()" > mongo-collections.txt
```

### 1.2 Document Current Configuration

Create inventory document:

```markdown
# Azure IoT Hub Configuration
- Hub Name: issec-dev
- Location: US East
- SKU: S1
- Device Count: XXX

# Blob Storage
- Account: issecstorage
- Containers:
  - scenaroiuser: XXX objects
  - scenariosquare: XXX objects

# MongoDB
- Version: X.X
- Database: scenario_db
- Collections: user, resend_message, square_buy, square_count
```

### 1.3 Set Up AWS Environment

```bash
# Clone repository
git clone https://github.com/sunnyheng/kiro-autonomous-test.git
cd kiro-autonomous-test

# Run setup script
./scripts/setup-environment.sh

# Verify setup
source venv/bin/activate
source .env
aws sts get-caller-identity
```

### 1.4 Deploy AWS Infrastructure

```bash
# Deploy CloudFormation stack
cd infrastructure
aws cloudformation create-stack \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --template-body file://cloudformation-template.yaml \
  --parameters \
    ParameterKey=ProjectName,ParameterValue=${PROJECT_NAME} \
    ParameterKey=Environment,ParameterValue=${ENVIRONMENT} \
  --capabilities CAPABILITY_NAMED_IAM \
  --region ${AWS_REGION}

# Wait for completion (5-10 minutes)
aws cloudformation wait stack-create-complete \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT}

# Get outputs
aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs'
```

### 1.5 Deploy Lambda Function

```bash
cd ../lambda-functions/iot-message-processor
./deploy.sh
```

## Phase 2: Data Migration

### 2.1 Export Azure Data

#### Export IoT Hub Device List

```bash
# Export device identities
az iot hub device-identity list \
  --hub-name issec-dev \
  --output json > azure-devices-export.json

# Extract device IDs
cat azure-devices-export.json | jq -r '.[].deviceId' > device-ids.txt
```

#### Export Blob Storage Data

```bash
# Create local directory
mkdir -p data-export/scenario-user
mkdir -p data-export/scenario-square

# Download all blobs from user container
az storage blob download-batch \
  --source scenaroiuser \
  --destination data-export/scenario-user \
  --connection-string "DefaultEndpointsProtocol=https;..."

# Download all blobs from square container
az storage blob download-batch \
  --source scenariosquare \
  --destination data-export/scenario-square \
  --connection-string "DefaultEndpointsProtocol=https;..."

# Count files
echo "User scenarios: $(ls data-export/scenario-user | wc -l)"
echo "Square scenarios: $(ls data-export/scenario-square | wc -l)"
```

#### Export MongoDB Data

```bash
# Export all collections
mongodump --db scenario_db --out data-export/mongodb

# Verify export
ls -lh data-export/mongodb/scenario_db/
```

### 2.2 Import Data to AWS

#### Import to S3

```bash
# Get S3 bucket name
S3_BUCKET=$(aws cloudformation describe-stacks \
  --stack-name ${PROJECT_NAME}-${ENVIRONMENT} \
  --query 'Stacks[0].Outputs[?OutputKey==`S3BucketName`].OutputValue' \
  --output text)

# Upload user scenarios
aws s3 sync data-export/scenario-user s3://${S3_BUCKET}/scenario-user/

# Upload square scenarios
aws s3 sync data-export/scenario-square s3://${S3_BUCKET}/scenario-square/

# Verify upload
aws s3 ls s3://${S3_BUCKET}/scenario-user/ --recursive | wc -l
aws s3 ls s3://${S3_BUCKET}/scenario-square/ --recursive | wc -l
```

#### Import to DynamoDB

Create import script `import-to-dynamodb.py`:

```python
#!/usr/bin/env python3
import json
import boto3
from bson import json_util

dynamodb = boto3.resource('dynamodb')

# Import user collection
with open('data-export/mongodb/scenario_db/user.json', 'r') as f:
    users = json.loads(f.read(), object_hook=json_util.object_hook)

user_table = dynamodb.Table('iot-backend-users-dev')
for user in users:
    item = {
        'user_id': user['user_id'],
        'car': user.get('car', []),
        'phone': user.get('phone', [])
    }
    user_table.put_item(Item=item)
    print(f"Imported user: {user['user_id']}")

# Import deleted messages
with open('data-export/mongodb/scenario_db/resend_message.json', 'r') as f:
    messages = json.loads(f.read(), object_hook=json_util.object_hook)

deleted_table = dynamodb.Table('iot-backend-deleted-messages-dev')
for msg in messages:
    item = {
        'user_id': msg['user_id'],
        'device_id': msg['device_id'],
        'deleted_id': msg.get('deleted_id', [])
    }
    deleted_table.put_item(Item=item)
    print(f"Imported deleted messages for: {msg['user_id']}/{msg['device_id']}")

# Import square buy data
with open('data-export/mongodb/scenario_db/square_buy.json', 'r') as f:
    purchases = json.loads(f.read(), object_hook=json_util.object_hook)

buy_table = dynamodb.Table('iot-backend-square-buy-dev')
for purchase in purchases:
    item = {
        'user_id': purchase['user_id'],
        'square_ids': purchase.get('square_ids', []),
        'is_bought': purchase.get('is_bought', True)
    }
    buy_table.put_item(Item=item)
    print(f"Imported purchases for: {purchase['user_id']}")

# Import square count data
with open('data-export/mongodb/scenario_db/square_count.json', 'r') as f:
    counts = json.loads(f.read(), object_hook=json_util.object_hook)

count_table = dynamodb.Table('iot-backend-square-count-dev')
for count_data in counts:
    item = {
        'square_id': count_data['square_id'],
        'count': count_data.get('count', 0)
    }
    count_table.put_item(Item=item)
    print(f"Imported count for square: {count_data['square_id']}")

print("\nData import complete!")
```

Run import:

```bash
python3 import-to-dynamodb.py
```

### 2.3 Verify Data Migration

```bash
# Verify S3
aws s3 ls s3://${S3_BUCKET}/scenario-user/ --recursive --summarize
aws s3 ls s3://${S3_BUCKET}/scenario-square/ --recursive --summarize

# Verify DynamoDB
aws dynamodb scan --table-name iot-backend-users-dev --select COUNT
aws dynamodb scan --table-name iot-backend-deleted-messages-dev --select COUNT
aws dynamodb scan --table-name iot-backend-square-buy-dev --select COUNT
aws dynamodb scan --table-name iot-backend-square-count-dev --select COUNT

# Compare counts with Azure
echo "Compare these numbers with Azure export counts"
```

## Phase 3: Infrastructure Deployment

### 3.1 Create IoT Things and Certificates

Create script `create-devices.sh`:

```bash
#!/bin/bash
set -e

IOT_ENDPOINT=$(aws iot describe-endpoint --endpoint-type iot:Data-ATS --query 'endpointAddress' --output text)
REGION=${AWS_REGION}
ACCOUNT_ID=${AWS_ACCOUNT_ID}

mkdir -p certs

while read device_id; do
  echo "Creating device: ${device_id}"
  
  # Create certificate
  aws iot create-keys-and-certificate \
    --set-as-active \
    --certificate-pem-outfile certs/${device_id}-certificate.pem.crt \
    --public-key-outfile certs/${device_id}-public.pem.key \
    --private-key-outfile certs/${device_id}-private.pem.key \
    --region ${REGION} > certs/${device_id}-cert-output.json
  
  CERT_ARN=$(cat certs/${device_id}-cert-output.json | jq -r '.certificateArn')
  
  # Create thing
  aws iot create-thing \
    --thing-name ${device_id} \
    --region ${REGION}
  
  # Create policy
  cat > certs/${device_id}-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["iot:Connect"],
      "Resource": "arn:aws:iot:${REGION}:${ACCOUNT_ID}:client/${device_id}"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:Publish"],
      "Resource": "arn:aws:iot:${REGION}:${ACCOUNT_ID}:topic/device/${device_id}/data"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:Subscribe"],
      "Resource": "arn:aws:iot:${REGION}:${ACCOUNT_ID}:topicfilter/device/${device_id}/commands"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:Receive"],
      "Resource": "arn:aws:iot:${REGION}:${ACCOUNT_ID}:topic/device/${device_id}/commands"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:GetThingShadow", "iot:UpdateThingShadow"],
      "Resource": "arn:aws:iot:${REGION}:${ACCOUNT_ID}:thing/${device_id}"
    }
  ]
}
EOF
  
  aws iot create-policy \
    --policy-name ${device_id}-policy \
    --policy-document file://certs/${device_id}-policy.json \
    --region ${REGION} || true
  
  aws iot attach-policy \
    --policy-name ${device_id}-policy \
    --target ${CERT_ARN} \
    --region ${REGION}
  
  aws iot attach-thing-principal \
    --thing-name ${device_id} \
    --principal ${CERT_ARN} \
    --region ${REGION}
  
  echo "✓ Device ${device_id} created"
done < device-ids.txt

echo "All devices created!"
```

Run the script:

```bash
chmod +x create-devices.sh
./create-devices.sh
```

### 3.2 Package Certificates for Devices

```bash
# Create distribution packages
mkdir -p device-packages

for device_id in $(cat device-ids.txt); do
  mkdir -p device-packages/${device_id}
  cp certs/${device_id}-certificate.pem.crt device-packages/${device_id}/
  cp certs/${device_id}-private.pem.key device-packages/${device_id}/
  cp certs/AmazonRootCA1.pem device-packages/${device_id}/
  
  # Create config file
  cat > device-packages/${device_id}/config.json <<EOF
{
  "endpoint": "${IOT_ENDPOINT}",
  "clientId": "${device_id}",
  "certificatePath": "${device_id}-certificate.pem.crt",
  "privateKeyPath": "${device_id}-private.pem.key",
  "rootCAPath": "AmazonRootCA1.pem"
}
EOF
  
  # Create zip package
  cd device-packages/${device_id}
  zip ../${device_id}-aws-config.zip *
  cd ../..
  
  echo "✓ Package created for ${device_id}"
done

echo "Device packages ready in device-packages/"
```

## Phase 4: Device Migration

### 4.1 Pilot Device Testing

Select 2-3 devices for pilot:

```bash
# Test devices
echo "car-test-1" > pilot-devices.txt
echo "phone-test-1" >> pilot-devices.txt
```

Update device firmware:
1. Deploy new firmware with AWS IoT SDK
2. Install certificates from device package
3. Update configuration with AWS endpoint

Test connectivity:

```bash
# Monitor device connections
aws iot search-index \
  --query-string "thingName:car-test-1" \
  --query "things[0].connectivity.connected"

# Test message flow
cd test-scripts
python device_simulator.py \
  --device-id car-test-1 \
  --device-type CAR \
  --user-id test-user \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/car-test-1-certificate.pem.crt \
  --key ../certs/car-test-1-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation sync

# Monitor Lambda logs
aws logs tail /aws/lambda/${LAMBDA_FUNCTION_NAME} --follow
```

### 4.2 Gradual Rollout

Roll out in batches:

**Week 1**: 10% of devices
**Week 2**: 40% of devices
**Week 3**: 80% of devices
**Week 4**: 100% of devices

For each batch:

1. Notify device owners
2. Deploy firmware update
3. Monitor for 24-48 hours
4. Address any issues before next batch

### 4.3 Monitor Migration Progress

Create monitoring dashboard:

```bash
# Device connection status
aws iot search-index \
  --query-string "connectivity.connected:true" \
  --query "length(things)"

# Lambda invocations
aws cloudwatch get-metric-statistics \
  --namespace AWS/Lambda \
  --metric-name Invocations \
  --dimensions Name=FunctionName,Value=${LAMBDA_FUNCTION_NAME} \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 300 \
  --statistics Sum

# S3 requests
aws cloudwatch get-metric-statistics \
  --namespace AWS/S3 \
  --metric-name AllRequests \
  --dimensions Name=BucketName,Value=${S3_BUCKET} \
  --start-time $(date -u -d '1 hour ago' +%Y-%m-%dT%H:%M:%S) \
  --end-time $(date -u +%Y-%m-%dT%H:%M:%S) \
  --period 300 \
  --statistics Sum
```

## Phase 5: Cutover

### 5.1 Final Verification

Before final cutover:

```bash
# Verify all devices migrated
TOTAL_DEVICES=$(cat device-ids.txt | wc -l)
CONNECTED_DEVICES=$(aws iot search-index --query-string "connectivity.connected:true" --query "length(things)")

echo "Total devices: ${TOTAL_DEVICES}"
echo "Connected to AWS: ${CONNECTED_DEVICES}"

# Verify data integrity
aws s3 ls s3://${S3_BUCKET}/scenario-user/ --recursive | wc -l
aws s3 ls s3://${S3_BUCKET}/scenario-square/ --recursive | wc -l

# Verify Lambda health
aws lambda get-function --function-name ${LAMBDA_FUNCTION_NAME} --query 'Configuration.State'
```

### 5.2 Stop Azure Event Hub Consumer

```bash
# SSH to Azure VM running consumer
ssh user@azure-vm

# Stop service
sudo systemctl stop iot-consumer

# Verify stopped
sudo systemctl status iot-consumer
```

### 5.3 Update DNS (if applicable)

If using custom domain:

```bash
# Update DNS records to point to AWS API Gateway or Application Load Balancer
# This depends on your specific architecture
```

### 5.4 Final Testing

Run end-to-end tests:

```bash
# Test all operations
for device in $(head -5 device-ids.txt); do
  echo "Testing ${device}..."
  python test-scripts/device_simulator.py \
    --device-id ${device} \
    --operation sync \
    --endpoint ${IOT_ENDPOINT} \
    --cert certs/${device}-certificate.pem.crt \
    --key certs/${device}-private.pem.key \
    --ca certs/AmazonRootCA1.pem
done
```

## Phase 6: Validation and Monitoring

### 6.1 Set Up CloudWatch Alarms

```bash
# Lambda errors
aws cloudwatch put-metric-alarm \
  --alarm-name ${PROJECT_NAME}-lambda-errors \
  --alarm-description "Lambda function errors" \
  --metric-name Errors \
  --namespace AWS/Lambda \
  --statistic Sum \
  --period 300 \
  --evaluation-periods 2 \
  --threshold 10 \
  --comparison-operator GreaterThanThreshold \
  --dimensions Name=FunctionName,Value=${LAMBDA_FUNCTION_NAME}

# DynamoDB throttling
aws cloudwatch put-metric-alarm \
  --alarm-name ${PROJECT_NAME}-dynamodb-throttles \
  --alarm-description "DynamoDB throttling events" \
  --metric-name UserErrors \
  --namespace AWS/DynamoDB \
  --statistic Sum \
  --period 300 \
  --evaluation-periods 2 \
  --threshold 5 \
  --comparison-operator GreaterThanThreshold
```

### 6.2 Monitor for Issues

Monitor for first 7 days:

- Lambda execution errors
- Device disconnections
- Data synchronization issues
- Performance degradation

### 6.3 Decommission Azure Resources

After 30 days of successful AWS operation:

```bash
# Stop Azure services
az iot hub delete --name issec-dev --resource-group iot-rg

# Delete storage account (after backup)
az storage account delete \
  --name issecstorage \
  --resource-group iot-rg \
  --yes

# Stop MongoDB (after final backup)
mongodump --db scenario_db --out final-backup-$(date +%Y%m%d)
sudo systemctl stop mongod

# Delete resource group
az group delete --name iot-rg --yes
```

## Rollback Procedures

### Emergency Rollback

If critical issues occur:

1. **Revert Devices to Azure**:
   ```bash
   # Deploy old firmware with Azure connection strings
   # Use existing Azure certificates/keys
   ```

2. **Restart Azure Event Hub Consumer**:
   ```bash
   ssh user@azure-vm
   sudo systemctl start iot-consumer
   ```

3. **Verify Azure Connectivity**:
   ```bash
   az iot hub show --name issec-dev --query "properties.state"
   ```

### Partial Rollback

If only some devices have issues:

1. Identify problematic devices
2. Revert those devices to Azure
3. Continue AWS migration for others
4. Debug issues offline
5. Re-migrate fixed devices

## Troubleshooting

### Common Issues

**Devices Cannot Connect**:
- Verify certificate not expired
- Check IoT policy permissions
- Verify endpoint URL correct
- Check device system time

**Messages Not Processed**:
- Verify Lambda function deployed
- Check IoT Rule enabled
- Review Lambda logs for errors
- Verify DynamoDB permissions

**Data Missing After Sync**:
- Verify S3 data imported correctly
- Check DynamoDB user records
- Review Lambda execution logs
- Test with device simulator

**Performance Issues**:
- Check Lambda concurrency limits
- Verify DynamoDB capacity mode
- Review S3 request patterns
- Enable X-Ray tracing for bottlenecks

### Support Resources

- AWS Documentation: https://docs.aws.amazon.com/iot/
- CloudWatch Logs Insights for debugging
- AWS Support (if Enterprise plan)
- Internal team escalation procedures

## Post-Migration Checklist

- [ ] All devices migrated and connected
- [ ] All data verified in AWS
- [ ] Lambda function working correctly
- [ ] CloudWatch alarms configured
- [ ] Monitoring dashboard created
- [ ] Documentation updated
- [ ] Team trained on AWS console
- [ ] Runbooks updated
- [ ] Azure resources backed up
- [ ] Azure resources decommissioned
- [ ] Cost optimization reviewed
- [ ] Security audit completed

## Conclusion

The migration from Azure to AWS is complete! The new AWS infrastructure provides:

- Better scalability with serverless architecture
- Improved monitoring and observability
- Enhanced security with IAM and certificates
- Cost optimization with pay-per-use pricing
- Easier integration with other AWS services

For ongoing operations, refer to:
- [ARCHITECTURE.md](ARCHITECTURE.md) for system design
- [DEPLOYMENT.md](DEPLOYMENT.md) for maintenance procedures
- [API.md](API.md) for message protocols
