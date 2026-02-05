import boto3
from dotenv import load_dotenv
from PIL import Image
import io
import os
import json
import ast
import traceback
from config.log import get_logger
from config.settings import AWS_ACCESS_KEY, AWS_SECRET_KEY, AWS_REGION, AWS_S3_REGION


logger = get_logger(__name__)

load_dotenv()


def load_and_resize_image(image_path, max_size=(1024, 1024)):
    """Load and resize image, ensuring it's in RGB format, then return bytes."""
    try:
        # Check if image exists
        print("resize-------->",image_path)
        if not os.path.exists(image_path):
            logger.error(f"Image file does not exist: {image_path}")
            return None

        if not os.access(image_path, os.R_OK):
            logger.error(f"No read permission for image: {image_path}")
            return None

        # Open image
        with Image.open(image_path) as img:
            logger.info(f"Image format: {img.format}, Original size: {img.size}")

            # Convert to RGB if needed
            if img.mode not in ["RGB", "RGBA"]:
                img = img.convert("RGB")

            # Resize properly
            img.thumbnail(max_size)

            # Save to byte stream
            byte_stream = io.BytesIO()
            img.save(byte_stream, format="PNG")

            return byte_stream.getvalue()
    except Exception as e:
        logger.error(f"Failed to load or resize image: {e}")
        return None

def convert_bytes(path):
    print("path------->",path)
    # path = os.path.normpath(path)
    with open(path,'rb') as img:
      img_byte = img.read()
    return img_byte

def get_bedrock_client():
    """
    Initialize and return a Bedrock client.
    """
    try:
        if not AWS_ACCESS_KEY or not AWS_SECRET_KEY or not AWS_REGION:
            raise ValueError("AWS credentials are not set in environment variables.")
        client = boto3.client(
            'bedrock-runtime',
            aws_access_key_id=AWS_ACCESS_KEY,
            aws_secret_access_key=AWS_SECRET_KEY,
            region_name=AWS_REGION,
        )
        print("Bedrock client initialized successfully.")
        logger.info("Bedrock client initialized successfully.")
        return client
    
    except Exception as e:
        logger.error(f"Error initializing Bedrock client: {e}")
        print(f"Error initializing Bedrock client: {e}")
        return None


def invoke_embedding_model(client, prompt):
    """
    Invoke the embedding model with the given prompt.

    Args:
        client: Bedrock client object.
        prompt: The input text for the embedding model.

    Returns:
        The embedding result.
    """
    try:
        embedding_payload = {
            "inputText": prompt
        }
        embedding_response = client.invoke_model(
            modelId="amazon.titan-embed-text-v2:0",
            contentType="application/json",
            accept="application/json",
            body=json.dumps(embedding_payload)
        )
        embedding_result = embedding_response['body'].read()
        embedding_result = ast.literal_eval(embedding_result.decode('utf-8'))
        return embedding_result['embedding']
    except Exception as e:
        # print(f"Error invoking embedding model: {e}")
        logger.error(f"Error invoking embedding model: {e}")
        return None

def vision_model(client, prompt, image_path):
    """
    Stream only the text content from Bedrock vision model using Converse API.

    Args:
        client: Bedrock runtime client.
        prompt (str): Prompt text.
        image_path (List[List[str]]): Nested list with image file paths (expects [[path]]).

    Yields:
        str: Text chunks from contentBlockDelta.
    """
    try:
        content = [{"text": prompt}]

        if image_path:
            path = image_path
            image_bytes = load_and_resize_image(path)

            content.append({
                "image": {
                    "format": "png",
                    "source": {"bytes": image_bytes}
                }
            })

        messages = [{"role": "user", "content": content}]
        inference_config = {
            "maxTokens": 4096,
            "temperature": 0.9,
            "topP": 0.1
        }

        response = client.invoke_model(
            modelId="us.meta.llama3-2-90b-instruct-v1:0",
            messages=messages,
            inferenceConfig=inference_config
        )
        
        response_body = response['body'].read().decode('utf-8')
        data = json.loads(response_body)
        return data.get('generation') or data.get('outputs') or data

    except Exception as e:
        return f"vision model invoking error {str(e)}"


def stream_vision_converse(client, prompt, image_paths:list , query):
    """
    Stream only the text content from Bedrock vision model using Converse API.

    Args:
        client: Bedrock runtime client.
        prompt (str): Prompt text.
        image_path (List[List[str]]): Nested list with image file paths (expects [[path]]).

    Yields:
        str: Text chunks from contentBlockDelta.
    """
    try:
        content = [{"text": prompt}]

        if image_paths:
            source_dict = {}
            if isinstance(image_paths, str):
                image_paths = [image_paths]
            for i, img_path in enumerate(image_paths, start=1):
                img_bytes = load_and_resize_image(img_path)
                source_dict[f"bytes"] = img_bytes

            content.append({
                "image": {
                    "format": "png",
                    "source": source_dict
                }
            })

        messages = [{"role": "user", "content": content}]
        inference_config = {
            "maxTokens": 4096,
            "temperature": 0.7,
            "topP": 0.3
        }

        response = client.converse_stream(
            modelId="us.meta.llama3-2-90b-instruct-v1:0",
            messages=messages,
            inferenceConfig=inference_config
        )

        stream = response.get("stream")
        if not stream:
            yield "[ERROR] No stream found"
            return
        stream_final = ""
        for event in stream:
            if "contentBlockDelta" in event:
                delta = event["contentBlockDelta"]["delta"]
                text = delta.get("text", "")
                if text:
                    yield text
                    stream_final += text
                    
            elif "metadata" in event:
                metadata = event["metadata"]
                usage = metadata.get("usage")
                if usage:
                    info = (
                        f"\nToken usage:\n"
                        f"  Input: {usage['inputTokens']}, "
                        f"Output: {usage['outputTokens']}, "
                        f"Total: {usage['totalTokens']}\n"
                    )
                    logger.debug(info)

        logger.info(f"Response : {stream_final}")

    except Exception as e:
        yield f"vision model invoking error {str(e)}"


def invoke_generative_model(client, prompt):

    try:
        payload = {
            "prompt": prompt,
            "temperature": 0.1,
            "max_gen_len": 100,
            "stop": ["\n"]
        }

        response = client.invoke_model(
            modelId="arn:aws:bedrock:us-east-1:498398192936:inference-profile/us.meta.llama3-2-90b-instruct-v1:0",
            contentType="application/json", 
            accept="application/json",
            body=json.dumps(payload)
        )

        response_body = response['body'].read().decode('utf-8')
        data = json.loads(response_body)
        return data.get('generation') or data.get('outputs') or data

    except Exception as e:
        # print(f"Error invoking generative model: {e}")
        logger.error(f"Error invoking generative model: {e}")
        traceback.print_exc()
        return None

def invoke_vision_converse(client, prompt, image_path):

    try:
        # Construct the initial message content
        content = [{"text": prompt}]

        # Process image input if provided
        if image_path:
            path = image_path  # Extract actual image path
            image_bytes = load_and_resize_image(path)
            content.append({"image": {"format": "png", "source": {"bytes": image_bytes}}})

        # Define the user message structure
        messages = [{"role": "user", "content": content}]
        
        # Configure inference settings
        inference_config = {"maxTokens": 4096, "temperature": 0.9, "topP": 0.1}

        # Make the API call
        response = client.converse(
            modelId="us.meta.llama3-2-90b-instruct-v1:0",
            messages=messages,
            inferenceConfig=inference_config
        )

        # Extract and compile the response text
        print(response)
        full_response =  response['output']['message']['content'][0]['text']
        
        if "usage" in response:
            usage = response["usage"]
            logger.info(f"\nToken usage:\n  Input: {usage['inputTokens']}, Output: {usage['outputTokens']}, Total: {usage['totalTokens']}\n")
            
        logger.info(f"Response: {full_response}")
        return full_response

    except Exception as e:
        logger.info(f"Vision model invoking error: {str(e)}")
        return None

def s3client():
    if not all([AWS_ACCESS_KEY, AWS_SECRET_KEY, AWS_S3_REGION]):
        raise EnvironmentError("Missing one or more AWS environment variables: AWS_ACCESS_KEY, AWS_SECRET_KEY, AWS_S3_REGION")

    return boto3.client(
        "s3",
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET_KEY,
        region_name=AWS_S3_REGION
    )

