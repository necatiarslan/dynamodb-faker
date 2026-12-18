from faker import Faker
import random
import json
from os import path
import base64
import datetime, time
from . import config, util, dynamodb
from .attribute_value import to_attribute_value, to_typed_attribute_value

def to_target(file_type, config_file_path, target_file_path, **kwargs) -> str :
    if file_type not in ["json"]:
        raise Exception(f"Wrong file_type = {file_type}")
    
    item_list = get_item_list(config_file_path, **kwargs)
    
    json_data = { "Items" : item_list, "Count" : len(item_list)}

    if path.isdir(target_file_path):
            temp_file_path = path.join(target_file_path, util.get_temp_filename() + util.get_file_extension(file_type))
            call_export_function(json_data, temp_file_path)
            util.log(f"data is exported to {temp_file_path} as {file_type}")
            result = temp_file_path 
    else:
        call_export_function(json_data, target_file_path)
        util.log(f"data is exported to {target_file_path} as {file_type}")
        result = target_file_path
    
    return result

def _json_default(value):
    # DynamoDB JSON writes binary (B / BS) values as base64 strings
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(value).decode("ascii")
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")

def call_export_function(json_data, target_file_path):
    with open(target_file_path, mode="w") as file:
        json.dump(json_data, file, indent=4, default=_json_default)

def to_json(config_file_path, target_file_path=None, **kwargs) -> str :
    if target_file_path is None:
        target_file_path = "."
    return to_target("json", config_file_path, target_file_path, **kwargs)

def to_dynamodb(config_file_path, target_file_path=None, **kwargs):
    configurator = config.Config(config_file_path)
    item_list = _get_item_list(configurator, **kwargs)
    table_name = configurator.get_table()
    batch = configurator.get_batch()
    sleep = configurator.get_sleep()
    dynamodb_client = dynamodb.get_dynamodb_client()
    on_item_insert_error = configurator.get_on_item_insert_error()
    write_mode = configurator.get_write_mode()

    key_names = None
    only_existing = False
    if write_mode == "update":
        key_names = configurator.get_key()
        if key_names is None:
            key_names = dynamodb.get_key_attribute_names(table_name, dynamodb_client=dynamodb_client)
            util.log(f"{table_name} key read from table: {', '.join(key_names)}")
        missing = [k for k in key_names if k not in [a["name"] for a in configurator.get_attributes()]]
        if missing:
            raise Exception(f"{table_name} key attribute(s) {', '.join(missing)} must be generated to update items")
        only_existing = configurator.get_if_item_missing() == "SKIP"

    operation = "update_item" if write_mode == "update" else "put_item"
    iteration = 1
    items_written = 0
    items_not_found = 0
    items_failed = 0
    for item in item_list:
        util.progress_bar(iteration, len(item_list), "Updating Dynamodb" if write_mode == "update" else "Inserting Dynamodb")
        try:
            if write_mode == "update":
                dynamodb.update_item(table_name, item, key_names, only_existing, dynamodb_client=dynamodb_client)
            else:
                dynamodb.put_item(table_name, item, dynamodb_client=dynamodb_client)
            items_written += 1
            if sleep > 0 and items_written % batch == 0:
                time.sleep(sleep / 1000)
        except Exception as e:
            if only_existing and dynamodb.is_conditional_check_failed(e):
                # if_item_missing: SKIP - the item does not exist, so it is left alone
                items_not_found += 1
            elif on_item_insert_error == "RAISE_ERROR":
                raise Exception(f"Dynamodb Table {table_name} {operation} error !!!\n{item}\n{e}")
            else:
                items_failed += 1
                util.log(f"skipped item {iteration} after {operation} error: {e}", util.FOREGROUND_COLOR.RED)
        
        iteration += 1
    
    if write_mode == "update":
        util.log(f"{items_written} item(s) updated in {table_name} dynamodb table")
        if items_not_found > 0:
            util.log(f"{items_not_found} item(s) skipped because they do not exist", util.FOREGROUND_COLOR.YELLOW)
    else:
        util.log(f"{items_written} item(s) inserted to {table_name} dynamodb table")
    if items_failed > 0:
        util.log(f"{items_failed} item(s) failed and were skipped", util.FOREGROUND_COLOR.RED)

    if target_file_path != None:
        file_type = "json"
        json_data = { "Items" : item_list, "Count" : len(item_list)}
        
        if path.isdir(target_file_path):
            target_file_path = path.join(target_file_path, util.get_temp_filename(table_name) + util.get_file_extension(file_type))
        
        call_export_function(json_data, target_file_path)
        util.log(f"data is exported to {target_file_path} as {file_type}")

def get_item_list(config_file_path:str, **kwargs):
    return _get_item_list(config.Config(config_file_path), **kwargs)

def _get_item_list(configurator, **kwargs):
    locale = None
    if "config" in configurator.config and "locale" in configurator.config["config"]:
        locale = configurator.get_locale()

    faker = Faker(locale)

    if "fake_provider" in kwargs:
        if not isinstance(kwargs["fake_provider"], list):
            faker.add_provider(kwargs["fake_provider"])
        else:
            for provider in kwargs["fake_provider"]:
                faker.add_provider(provider)

    table_name = configurator.get_table()
    row_count = configurator.get_rowcount()
    attribute_list = configurator.get_attributes()
    python_import = configurator.get_python_import()

    json_data = {}
    iteration = 1
    for attr in attribute_list:
        attr_name = attr["name"]
        if "data" in attr:
            data_command = attr["data"]
        else:
            data_command = "fake.word()"

        util.progress_bar(iteration, len(attribute_list), attr_name)

        fake_data = generate_fake_value_list(faker, data_command, row_count, attr, python_import, json_data, **kwargs)
        json_data[attr_name] = fake_data

        iteration += 1

    items = []
    iteration = 1
    for row in range(row_count):
        util.progress_bar(iteration, row_count, "Shaping JSON")
        item = {}
        for attr in attribute_list:
            attr_name = attr["name"]
            attr_data = json_data[attr_name][row]
            item[attr_name] = to_typed_attribute_value(attr_data, attr.get("type"), f"{table_name}/{attr_name} row {row + 1}")

        items.append(item)

        iteration += 1

    util.log(f"{table_name} fake data created")
    return items

def get_attribute_type_value(data, table_name, attr_name):
    """Return (dynamodb_type, value) for a Python value, e.g. ("N", "5")."""
    [(attr_type, attr_value)] = to_attribute_value(data, f"{table_name}/{attr_name}").items()
    return attr_type, attr_value

def generate_fake_value_list(fake: Faker, command, row_count, attribute_config, python_import, json_data, **kwargs):
    result = None
    
    attribute_name = attribute_config["name"]

    null_indexies = set()
    if "null_percentage" in attribute_config:
        null_percentge = util.parse_null_percentge(attribute_config["null_percentage"])
        null_count = min(round(row_count * null_percentge), row_count)
        # sample without replacement so the null rate matches the configured percentage
        null_indexies = set(random.sample(range(1, row_count+1), null_count))


    fake_data = []
    for row_id in range(1, row_count+1):
        if row_id in null_indexies:
            fake_data.append(None) #add null data
            continue

        variables = {
            "random": random,
            "fake": fake,
            "result": result,
            "command": command,
            "row_id": row_id
            }
        
        if "custom_function" in kwargs:
            if isinstance(kwargs["custom_function"], list):
                for func in kwargs["custom_function"]:
                    variables[func.__name__] = func
            else:
                func = kwargs["custom_function"]
                variables[func.__name__] = func
        
        if python_import and isinstance(python_import, list):
            for library_name in python_import:
                variables[library_name] = __import__(library_name)

        for key in json_data:
            variables[key] = json_data[key][row_id-1]

        try:
            exec(f"result = {command}", variables)
            result = variables["result"]
        except Exception as e:
            util.log(f"Data Generation Error Name:{attribute_name} Command: {command}")
            raise e

        if isinstance(result, (datetime.date, datetime.datetime)):
            result = result.isoformat()

        fake_data.append(result)

    return fake_data
