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

def get_key_attribute_names(table_name, dynamodb_client=None):
    """Read the table's key attribute names (partition key first) with DescribeTable."""
    if dynamodb_client is None:
        dynamodb_client = get_dynamodb_client()

    response = dynamodb_client.describe_table(TableName=table_name)
    key_schema = response["Table"]["KeySchema"]
    # HASH (partition key) first, then RANGE (sort key)
    key_schema = sorted(key_schema, key=lambda k: 0 if k["KeyType"] == "HASH" else 1)
    return [k["AttributeName"] for k in key_schema]

def build_update_item_params(table_name, item, key_names, only_existing=False):
    """Turn a generated item into UpdateItem parameters.

    Key attributes go into Key; every other attribute is SET (NULL values are set to NULL).
    Placeholders (#a0, :v0) avoid clashes with DynamoDB reserved words such as name or status.
    With only_existing the update fails with ConditionalCheckFailedException when the item is missing.
    """
    key = {}
    for key_name in key_names:
        if key_name not in item:
            raise Exception(f"key attribute {key_name} is missing from the item")
        key_type = next(iter(item[key_name]))
        if key_type not in ["S", "N", "B"]:
            raise Exception(f"key attribute {key_name} must be S, N or B, got {key_type}")
        key[key_name] = item[key_name]

    params = {"TableName": table_name, "Key": key}
    names = {}
    values = {}
    set_parts = []
    for name, value in item.items():
        if name in key:
            continue
        index = len(set_parts)
        names[f"#a{index}"] = name
        values[f":v{index}"] = value
        set_parts.append(f"#a{index} = :v{index}")

    if set_parts:
        params["UpdateExpression"] = "SET " + ", ".join(set_parts)
        params["ExpressionAttributeValues"] = values

    if only_existing:
        names["#k0"] = key_names[0]
        params["ConditionExpression"] = "attribute_exists(#k0)"

    if names:
        params["ExpressionAttributeNames"] = names

    return params

def update_item(table_name, item, key_names, only_existing=False, dynamodb_client=None):
    if dynamodb_client is None:
        dynamodb_client = get_dynamodb_client()

    params = build_update_item_params(table_name, item, key_names, only_existing)
    return dynamodb_client.update_item(**params)

def is_conditional_check_failed(error):
    response = getattr(error, "response", None) or {}
    return response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"
