# [Deploy static website on s3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/HostingWebsiteOnS3Setup.html)

## Method A - Using AWS CLI Commands

- [ ] Step 1: Create a bucket
- [ ] Step 2: Enable static website hosting
- [ ] Step 3: Edit Block Public Access settings
- [ ] Step 4: Add a bucket policy that makes your bucket content publicly available
- [ ] Step 5: Configure an index document
- [ ] Step 6: Configure an error document
- [ ] Step 7: Test your website endpoint
- [ ] Step 8: Clean up

```bash
BUCKET_NAME='portfolio.ajaydwivedi.in'
SITE_DIR=$BUCKET_NAME
REGION='ap-south-1'

# Step 1: Create a bucket
aws s3 mb s3://$BUCKET_NAME --region $REGION
aws s3 ls

# Step 2: Enable static website hosting
# (put-bucket-website turns hosting on; the index document is set here and
# the error document is added in Step 6)
aws s3api put-bucket-website \
  --bucket $BUCKET_NAME \
  --website-configuration '{"IndexDocument": {"Suffix": "index.html"}}'

# Step 3: Edit Block Public Access settings
# Turn off the four blocks so a public-read bucket policy is allowed.
aws s3api put-public-access-block \
  --bucket $BUCKET_NAME \
  --public-access-block-configuration \
  "BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false"

# Step 4: Add a bucket policy that makes your bucket content publicly available
cat > /tmp/bucket-policy.json <<EOF
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadGetObject",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::$BUCKET_NAME/*"
    }
  ]
}
EOF
aws s3api put-bucket-policy --bucket $BUCKET_NAME --policy file:///tmp/bucket-policy.json

# Step 5: Configure an index document
# Already set in Step 2. Check it:
aws s3api get-bucket-website --bucket $BUCKET_NAME

# Step 6: Configure an error document
aws s3api put-bucket-website \
  --bucket $BUCKET_NAME \
  --website-configuration '{"IndexDocument": {"Suffix": "index.html"}, "ErrorDocument": {"Key": "error.html"}}'

# Dummy: Upload sample content (replace with your own site files, e.g. `aws s3 sync out/ s3://$BUCKET_NAME`)
echo '<h1>Hello from S3</h1>' > /tmp/index.html
echo '<h1>Page not found</h1>' > /tmp/error.html
aws s3 cp /tmp/index.html s3://$BUCKET_NAME/index.html --content-type text/html
aws s3 cp /tmp/error.html s3://$BUCKET_NAME/error.html --content-type text/html

# Real - Upload content of portfolio.ajaydwivedi.in
aws s3 cp $SITE_DIR/index.html s3://$BUCKET_NAME/index.html --region $REGION
aws s3 cp $SITE_DIR/img/Ajay-Kumar-Dwivedi.jpeg s3://$BUCKET_NAME/img/Ajay-Kumar-Dwivedi.jpeg --region $REGION
aws s3 cp $SITE_DIR/Ajay_Kumar_Dwivedi.pdf s3://$BUCKET_NAME/Ajay_Kumar_Dwivedi.pdf --region $REGION

# Step 7: Test your website endpoint
# The endpoint format depends on region. Check the exact URL in the console
# under Properties > Static website hosting. Common forms:
#   http://$BUCKET_NAME.s3-website-$REGION.amazonaws.com   (us-east-1 and older regions)
#   http://$BUCKET_NAME.s3-website.$REGION.amazonaws.com   (newer regions)
curl -i http://$BUCKET_NAME.s3-website.$REGION.amazonaws.com/
curl -i http://$BUCKET_NAME.s3-website.$REGION.amazonaws.com/missing-page

# Step 8: Clean up
aws s3 rm s3://$BUCKET_NAME --recursive
aws s3 rb s3://$BUCKET_NAME
rm -f /tmp/bucket-policy.json /tmp/index.html /tmp/error.html
```

## Method B - Using AWS CloudFront Stack

## Method C - Using Terraform Config
