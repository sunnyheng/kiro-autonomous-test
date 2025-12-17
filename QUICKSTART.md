# Quick Start Guide

Get the AWS IoT Backend up and running in under 30 minutes.

## Prerequisites

- AWS Account
- AWS CLI configured (`aws configure`)
- Python 3.11+
- Git

## 5-Minute Setup

### 1. Clone and Setup

```bash
git clone https://github.com/sunnyheng/kiro-autonomous-test.git
cd kiro-autonomous-test
./scripts/setup-environment.sh
source venv/bin/activate
source .env
```

### 2. Deploy Infrastructure

```bash
cd infrastructure
aws cloudformation create-stack \
  --stack-name iot-backend-dev \
  --template-body file://cloudformation-template.yaml \
  --parameters \
    ParameterKey=ProjectName,ParameterValue=iot-backend \
    ParameterKey=Environment,ParameterValue=dev \
  --capabilities CAPABILITY_NAMED_IAM

# Wait for completion (5-10 minutes)
aws cloudformation wait stack-create-complete --stack-name iot-backend-dev
```

### 3. Deploy Lambda

```bash
cd ../lambda-functions/iot-message-processor
./deploy.sh
```

### 4. Create Test Device

```bash
cd ../..

# Get IoT endpoint
export IOT_ENDPOINT=$(aws iot describe-endpoint --endpoint-type iot:Data-ATS --query 'endpointAddress' --output text)
export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)

# Create device
DEVICE_ID="test-car"

aws iot create-keys-and-certificate \
  --set-as-active \
  --certificate-pem-outfile certs/${DEVICE_ID}-cert.pem.crt \
  --public-key-outfile certs/${DEVICE_ID}-public.pem.key \
  --private-key-outfile certs/${DEVICE_ID}-private.pem.key \
  > certs/${DEVICE_ID}-output.json

CERT_ARN=$(cat certs/${DEVICE_ID}-output.json | jq -r '.certificateArn')

aws iot create-thing --thing-name ${DEVICE_ID}

# Create and attach policy
cat > certs/${DEVICE_ID}-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["iot:Connect"],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:client/${DEVICE_ID}"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:Publish"],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:topic/device/${DEVICE_ID}/*"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:Subscribe", "iot:Receive"],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:*"
    },
    {
      "Effect": "Allow",
      "Action": ["iot:GetThingShadow", "iot:UpdateThingShadow"],
      "Resource": "arn:aws:iot:${AWS_REGION}:${AWS_ACCOUNT_ID}:thing/${DEVICE_ID}"
    }
  ]
}
EOF

aws iot create-policy --policy-name ${DEVICE_ID}-policy --policy-document file://certs/${DEVICE_ID}-policy.json
aws iot attach-policy --policy-name ${DEVICE_ID}-policy --target ${CERT_ARN}
aws iot attach-thing-principal --thing-name ${DEVICE_ID} --principal ${CERT_ARN}

echo "Device ${DEVICE_ID} created successfully!"
```

### 5. Test Connection

```bash
cd test-scripts
pip install -r requirements.txt

python device_simulator.py \
  --device-id test-car \
  --device-type CAR \
  --user-id test-user \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/test-car-cert.pem.crt \
  --key ../certs/test-car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation sync
```

You should see:
```
Device test-car connected to AWS IoT Core
Subscribed to device/test-car/commands
Requesting data sync...
[D2C] Sent SYNC message to device/test-car/data
Waiting for cloud messages... (Press Ctrl+C to exit)
```

### 6. Monitor Logs

In another terminal:

```bash
# Watch Lambda logs
aws logs tail /aws/lambda/iot-backend-message-processor-dev --follow
```

## What's Next?

### Add Sample Data

```bash
# Get S3 bucket
S3_BUCKET=$(aws cloudformation describe-stacks \
  --stack-name iot-backend-dev \
  --query 'Stacks[0].Outputs[?OutputKey==`S3BucketName`].OutputValue' \
  --output text)

# Create sample scenario
cat > /tmp/sample.json <<EOF
{
  "id": 1001,
  "name": "Sample Scenario",
  "description": "Test scenario",
  "data": "scenario content"
}
EOF

# Upload to S3
aws s3 cp /tmp/sample.json s3://${S3_BUCKET}/scenario-user/1001
```

### Add User Data

```bash
# Get DynamoDB table
USER_TABLE=$(aws cloudformation describe-stacks \
  --stack-name iot-backend-dev \
  --query 'Stacks[0].Outputs[?OutputKey==`UserTableName`].OutputValue' \
  --output text)

# Create user record
aws dynamodb put-item \
  --table-name ${USER_TABLE} \
  --item '{
    "user_id": {"S": "test-user"},
    "car": {"L": [{"S": "test-car"}]},
    "phone": {"L": [{"S": "test-phone"}]}
  }'
```

### Test All Operations

```bash
cd test-scripts

# Test SYNC
python device_simulator.py \
  --device-id test-car \
  --device-type CAR \
  --user-id test-user \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/test-car-cert.pem.crt \
  --key ../certs/test-car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation sync

# Test ADD
python device_simulator.py \
  --device-id test-car \
  --device-type CAR \
  --user-id test-user \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/test-car-cert.pem.crt \
  --key ../certs/test-car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation add

# Test DELETE
python device_simulator.py \
  --device-id test-car \
  --device-type CAR \
  --user-id test-user \
  --endpoint ${IOT_ENDPOINT} \
  --cert ../certs/test-car-cert.pem.crt \
  --key ../certs/test-car-private.pem.key \
  --ca ../certs/AmazonRootCA1.pem \
  --operation delete
```

## Cleanup

To remove everything:

```bash
# Delete CloudFormation stack (this removes most resources)
aws cloudformation delete-stack --stack-name iot-backend-dev

# Wait for deletion
aws cloudformation wait stack-delete-complete --stack-name iot-backend-dev

# Delete IoT resources
aws iot detach-thing-principal --thing-name test-car --principal ${CERT_ARN}
aws iot detach-policy --policy-name test-car-policy --target ${CERT_ARN}
aws iot update-certificate --certificate-id $(echo ${CERT_ARN} | cut -d'/' -f2) --new-status INACTIVE
aws iot delete-certificate --certificate-id $(echo ${CERT_ARN} | cut -d'/' -f2) --force-delete
aws iot delete-thing --thing-name test-car
aws iot delete-policy --policy-name test-car-policy

# Empty S3 bucket
aws s3 rm s3://${S3_BUCKET} --recursive
```

## Common Issues

### Issue: "Certificate validation failed"
**Solution**: Make sure you're using the correct endpoint and the certificate is active.

### Issue: "Lambda timeout"
**Solution**: Increase timeout in CloudFormation template or check DynamoDB data.

### Issue: "Device cannot connect"
**Solution**: Verify IoT policy allows connection and topics match.

### Issue: "No data returned from SYNC"
**Solution**: Make sure you've added sample data to S3 and user record to DynamoDB.

## Next Steps

- Read [ARCHITECTURE.md](docs/ARCHITECTURE.md) to understand the system
- Review [API.md](docs/API.md) for message formats
- Check [DEPLOYMENT.md](docs/DEPLOYMENT.md) for production setup
- See [MIGRATION_GUIDE.md](docs/MIGRATION_GUIDE.md) if migrating from Azure

## Support

For issues:
1. Check CloudWatch Logs: `/aws/lambda/iot-backend-message-processor-dev`
2. Review IoT Core logs in CloudWatch
3. Verify IAM permissions
4. Check security groups (if using VPC)

## Resources

- AWS IoT Core Console: https://console.aws.amazon.com/iot/
- CloudWatch Logs: https://console.aws.amazon.com/cloudwatch/
- S3 Console: https://console.aws.amazon.com/s3/
- DynamoDB Console: https://console.aws.amazon.com/dynamodb/

---

**Congratulations!** You now have a working AWS IoT Backend system. 🎉
