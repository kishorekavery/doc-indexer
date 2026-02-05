import boto3

# Initialize S3 client/resource
s3 = boto3.resource('s3')
bucket_name = 'maintwizai'

master_prefix = 'apollo'
prefix= 'processed_pdfs'
prefix_final = f'{master_prefix}/{prefix}/'
# thermax-boiler-operation.pdf
# pump_troubleshooting_table.pdf'  
bucket = s3.Bucket(bucket_name)

# Step 1: List all files
files = list(bucket.objects.filter(Prefix=prefix_final))

if not files:
    print("No files found.")
else:
    print(f"{prefix_final} path contains {len(files)} files:")
    for obj in files:
        print(f"- {obj.key}")
    