import argparse
from . import dynamodbfaker

def main():
    parser = argparse.ArgumentParser(description=get_description())
    parser.add_argument('--config', required=True, help='Config yaml file path')
    parser.add_argument('--target', required=False, help='Target folder/file')
    parser.add_argument('--to', required=False, choices=['file', 'dynamodb'], default='file', help='Write to dynamodb/file (default: file)')

    args = parser.parse_args()

    if args.to == "dynamodb":
        # only export a json file when --target is given explicitly
        dynamodbfaker.to_dynamodb(args.config, args.target)
    else:
        dynamodbfaker.to_target("json", args.config, args.target or ".")

def get_description():
    return "more detail: https://github.com/necatiarslan/dynamodb-faker/blob/main/README.md"

if __name__ == '__main__':
    main()



