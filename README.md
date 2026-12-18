# Dynamodb Faker
dynamodbfaker is a versatile Python package that empowers you to effortlessly create realistic but synthetic dynamodb data for a wide range of applications. If you need to generate test data for software development, this tool simplifies the process with an intuitive schema definition in YAML format.

### Key Features
**Schema Definition:** Define your target schema using a simple YAML file. Specify the structure of your table, attribute names and fake data generation code.

**Faker and Randomization:** Leverage the power of the Faker library and random data generation to create authentic-looking fake data that mimics real-world scenarios.

**Insert to Your Dynamodb Table:**
Insert generated data directly to your dynamodb table. 

### Installation
Requires Python 3.10 or later.
```bash 
pip install dynamodbfaker
```

### AWS Credentials
dynamodbfaker uses your local Aws Credentials to access Aws. You need to setup them also to access Aws. \
Aws credentials are basicaly a config file under ~/.aws/credentials which contains your access key, secret key and/or tokens. \
Here is how you can setup \
Youtube : https://www.youtube.com/watch?v=qmtDRmplMG4 \
Aws Doc : https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-files.html 

### Sample Yaml File
```
version: 1
config:
  locale: en_US                       #OPTIONAL faker locale Default:en_US
  on_item_insert_error: RAISE_ERROR   #OPTIONAL RAISE_ERROR, SKIP Default:RAISE_ERROR
  python_import:
    - datetime
aws:
  region: us-east-1                   #OPTIONAL Default:the region of the current session
  credentials_profile: default        #OPTIONAL the profile name in your local .aws/config file Default:the default AWS credential chain
dynamodb_table:
  table_name: person                  # MANDATORY
  row_count: 10000                    #OPTIONAL Default 10
  batch: 10                           #OPTIONAL Batch size when inserting dynamodb
  sleep: 1000                         #OPTIONAL Sleep time between inserts to dynamodb
  write_mode: put                     #OPTIONAL put, update Default:put  see Updating Existing Items
  attributes:
    - name: id                        #MANDATORY
      data: row_id                    #OPTIONAL Default fake.word()
    - name: first_name
      data: fake.first_name()
    - name: last_name
      data: fake.last_name()
    - name: full_name
      data: first_name + " " + last_name   # You can use previous attributes
    - name: age
      data: fake.random_int(18, 90)
    - name: dob
      data: fake.date_of_birth()
    - name: street_address
      data: fake.street_address()
    - name: city
      data: fake.city()
    - name: state_abbr
      data: fake.state_abbr()
    - name: postcode
      data: fake.postcode()
    - name: gender
      data: random.choice(["male", "female"])
      null_percentage: 0.3                # OPTIONAL share of rows set to NULL (0.3 or "30%")
    - name: left_handed
      data: fake.pybool()
    - name: height
      data: None
    - name: tags
      data: set(fake.words(3, unique=True))  # SS (string set)
    - name: address
      data: "{'city': fake.city(), 'zip': fake.postcode()}"   # M (map), quoted because it starts with {
    - name: phone_numbers
      type: SS                            #OPTIONAL declare the DynamoDB type, see Data Types
      data: "[fake.phone_number() for _ in range(2)]"
```
Note: an attribute with `null_percentage` is `None` in those rows when later attributes refer to it, so guard for it, e.g. `gender or "unknown"`.

[full yml example](tests/test_table.yaml)

### Data Types
The DynamoDB type of each attribute is inferred from the Python value its `data` expression returns:

| Python value | DynamoDB type | Example `data` |
|---|---|---|
| `str` | `S` | `fake.name()` |
| `int`, `float`, `Decimal` | `N` | `fake.random_int(1, 100)` |
| `bool` | `BOOL` | `fake.pybool()` |
| `None` | `NULL` | `None` |
| `bytes` | `B` | `fake.binary(length=16)` |
| `date`, `datetime`, `time` | `S` (ISO 8601) | `fake.date_of_birth()` |
| `set` of strings | `SS` | `set(fake.words(3, unique=True))` |
| `set` of numbers | `NS` | `"{fake.random_int(1, 9), 10}"` |
| `set` of bytes | `BS` | `"{fake.binary(4), fake.binary(4)}"` |
| `list`, `tuple` | `L` | `"[fake.word() for _ in range(3)]"` |
| `dict` with string keys | `M` | `"{'city': fake.city(), 'zip': fake.postcode()}"` |

Lists and maps can be nested and can hold any of these types.

You can also add an optional `type` to an attribute (`S`, `N`, `B`, `BOOL`, `NULL`, `SS`, `NS`, `BS`, `L`, `M`). The generated value is then checked against it, and for `SS`, `NS` and `BS` a list is turned into a set, so `type: SS` with `data: fake.words(3, unique=True)` gives a string set. Rows set to null by `null_percentage` are always written as `NULL`, whatever the type.

Things to know:
- Quote a `data` expression that starts with `{` or `[`, otherwise YAML reads it as its own map or list.
- Quote `type: "NULL"`, otherwise YAML reads it as an empty value.
- DynamoDB does not allow empty sets, mixed sets (strings and numbers together) or NaN/infinite numbers, so these raise an error.
- Set elements are written in sorted order, and duplicates are removed.
- In JSON exports, `B` and `BS` values are written as base64 strings, the DynamoDB JSON format.

### Updating Existing Items
By default every item is written with PutItem, which replaces the whole item. Set `write_mode: update` to write with UpdateItem instead: each generated item is matched to a table item by its key, only the generated attributes are set, and every other attribute on the item is kept.

```
dynamodb_table:
  table_name: person
  row_count: 100
  write_mode: update        # put, update Default:put
  key: id                   #OPTIONAL key attribute(s), e.g. id or [user_id, created_at] Default:read from the table
  if_item_missing: SKIP     #OPTIONAL CREATE, SKIP Default:CREATE
  attributes:
    - name: id              # key attributes must be generated so items can be matched
      data: row_id
    - name: loyalty_points
      data: fake.random_int(0, 5000)
```

- `key` lists the partition key and, if the table has one, the sort key. Without it, dynamodbfaker reads the key from the table with DescribeTable, which needs the `dynamodb:DescribeTable` permission. The key attributes must be in `attributes` and must not use `null_percentage`.
- `if_item_missing: CREATE` updates the item if it exists and creates it if it does not. `if_item_missing: SKIP` only updates items that already exist; missing ones are counted and left alone, and are not treated as errors.
- Attributes that are generated as null are set to `NULL` on the item; they are not removed.
- `on_item_insert_error`, `batch` and `sleep` work the same as in put mode.

### Sample Code
```python
import dynamodbfaker

# insert fake data to your dynamodb table
dynamodbfaker.to_dynamodb("test_table.yaml")

# insert fake data to your dynamodb table and export to target folder in json format
dynamodbfaker.to_dynamodb("test_table.yaml", "./target_folder")

# export in json format
dynamodbfaker.to_json("test_table.yaml", "./target_folder")

# you can use customer faker provider
from faker_education import SchoolProvider

dynamodbfaker.to_json("test_table.yaml", "./target_folder", fake_provider=SchoolProvider)
# multiple custom provider in list also works
```

### Sample CLI Command
You can use dynamodbfaker in your terminal for adhoc needs or shell script to automate fake data generation. \
Faker custom providers and custom functions are not supported in CLI.
```bash
# insert fake data to your dynamodb table (no json file is written)
dynamodbfaker --config test_table.yaml --to dynamodb

# insert fake data to your dynamodb table and export to target_folder in json format
dynamodbfaker --config test_table.yaml --to dynamodb --target ./target_folder 

# exports to current folder in json format
dynamodbfaker --config test_table.yaml

# exports to target folder in json format
dynamodbfaker --config test_table.yaml --target ./target_folder 

# exports to target file in json format 
dynamodbfaker --config test_table.yaml --target ./target_folder/target_file.json
```

### Sample JSON Output
```json
{
    "Items": [
        {
            "id": {
                "N": "1"
            },
            "first_name": {
                "S": "Connie"
            },
            "last_name": {
                "S": "Skinner"
            },
            "full_name": {
                "S": "Connie Skinner"
            },
            "age": {
                "N": "89"
            },
            "dob": {
                "S": "1968-09-25"
            },
            "street_address": {
                "S": "5939 Christopher Crescent Apt. 747"
            },
            "city": {
                "S": "North Mistyside"
            },
            "state_abbr": {
                "S": "HI"
            },
            "postcode": {
                "S": "67235"
            },
            "gender": {
                "S": "male"
            },
            "left_handed": {
                "BOOL": true
            },
            "height": {
                "NULL": true
            }
        },
        {
            "id": {
                "N": "2"
            },
            "first_name": {
                "S": "Carla"
            },
            "last_name": {
                "S": "Robles"
            },
            "age": {
                "N": "54"
            },
            "dob": {
                "S": "1921-12-08"
            },
            "street_address": {
                "S": "35264 Jones Squares"
            },
            "city": {
                "S": "Michelleland"
            },
            "state_abbr": {
                "S": "TX"
            },
            "postcode": {
                "S": "94786"
            },
            "gender": {
                "S": "female"
            },
            "left_handed": {
                "BOOL": false
            },
            "height": {
                "NULL": true
            }
        }
    ],
    "Count": 2
}
```

### Custom Functions
With Dynamodb Faker, you have the flexibility to provide your own custom functions to generate column data. This advanced feature empowers developers to create custom fake data generation logic that can pull data from a database, API, file, or any other source as needed. You can also supply multiple functions in a list, allowing for even more versatility. The custom function you provide should return a single value, giving you full control over your synthetic data generation.

```python
from dynamodbfaker import dynamodbfaker
from faker import Faker

fake = Faker()
def get_level():
    return f"level {fake.random_int(1, 5)}"

dynamodbfaker.to_json("test_table.yaml", "./target_folder", custom_function=get_level)
```
Add get_level function to your yaml file
```
version: 1
config:
  locale: en_US #faker locale Default:en_US
  on_item_insert_error: RAISE_ERROR #RAISE_ERROR, SKIP Default:RAISE_ERROR
aws:
  region: us-east-1
  credentials_profile: default #the profile name in your local .aws/config file Default:the default AWS credential chain
dynamodb_table:
  table_name: person
  row_count: 10000
  attributes:
    - name: id
      data: row_id
    - name: first_name
      data: fake.first_name()
    - name: last_name
      data: fake.last_name()
    - name: age
      data: fake.random_int(18, 90)
    - name: level
      data: get_level() # custom function
```


### Faker Functions List
https://faker.readthedocs.io/en/master/providers.html#

### Bug Report & New Feature Request
https://github.com/necatiarslan/dynamodb-faker/issues/new 


### Todo
- Global Variables, Row Variables

### Nice To Have
- 

Follow me on linkedin to get latest news \
https://www.linkedin.com/in/necati-arslan/

Thanks, \
Necati ARSLAN \
necatia@gmail.com


