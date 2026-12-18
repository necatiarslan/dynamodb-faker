import boto3
from . import util
from . import config

def get_dynamodb_client():
    configurator = config.Config.get_current()
    region = configurator.get_region()
    profile = configurator.get_profile()

    session = boto3.Session(profile_name=profile, region_name=region)
    util.log(f"using aws profile {profile or '(default credential chain)'}, region {session.region_name}")
    return session.client("dynamodb")

def put_item(table_name, item, dynamodb_client=None):
    if dynamodb_client is None:
        dynamodb_client = get_dynamodb_client()
    
    response = dynamodb_client.put_item(
        TableName = table_name,
        Item = item
    )

    return response