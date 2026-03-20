import sys
import pathlib
import boto3
sys.path.append(str(pathlib.Path(__file__).parent.parent))
from config.settings import (
    AWS_ACCESS_KEY,
    AWS_SECRET_KEY,
    AWS_S3_REGION
)

def s3client():
    if not all([AWS_ACCESS_KEY, AWS_SECRET_KEY, AWS_S3_REGION]):
        raise EnvironmentError("Missing one or more AWS environment variables: AWS_ACCESS_KEY, AWS_SECRET_KEY, AWS_S3_REGION")

    session = boto3.Session(
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET_KEY,
        region_name=AWS_S3_REGION,
        aws_session_token=None # Explicitly no token
    )
    return session.client("s3")