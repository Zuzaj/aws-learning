
# Welcome to your CDK Python project!

This is a blank project for CDK development with Python.

The `cdk.json` file tells the CDK Toolkit how to execute your app.

This project is set up like a standard Python project.  The initialization
process also creates a virtualenv within this project, stored under the `.venv`
directory.  To create the virtualenv it assumes that there is a `python3`
(or `python` for Windows) executable in your path with access to the `venv`
package. If for any reason the automatic creation of the virtualenv fails,
you can create the virtualenv manually.

To manually create a virtualenv on MacOS and Linux:

```
$ python3 -m venv .venv
```

After the init process completes and the virtualenv is created, you can use the following
step to activate your virtualenv.

```
$ source .venv/bin/activate
```

If you are a Windows platform, you would activate the virtualenv like this:

```
% .venv\Scripts\activate.bat
```

or if you are using PowerShell:

```
.\.venv\Scripts\Activate.ps1
```

Once the virtualenv is activated, you can install the required dependencies.

```
$ pip install -r requirements.txt
```

At this point you can now synthesize the CloudFormation template for this code.

```
$ cdk synth
```

To add additional dependencies, for example other CDK libraries, just add
them to your `requirements.txt` file and rerun the `python -m pip install -r requirements.txt`
command.

## Useful commands

 * `cdk ls`          list all stacks in the app
 * `cdk synth`       emits the synthesized CloudFormation template
 * `cdk deploy`      deploy this stack to your default AWS account/region
 * `cdk diff`        compare deployed stack with current state
 * `cdk docs`        open CDK documentation

Enjoy!

## Local testing with SAM CLI

Unit tests (`python -m pytest tests -q`) need nothing but Python. To run the Lambdas the way AWS does
(Linux container, your real layers, real API Gateway events) use the SAM CLI. It runs on the template that
`cdk synth` produces, so there is no second template to keep in sync, and the Lambdas talk to
**DynamoDB Local** in Docker instead of AWS: free, offline, and your real tables are never touched.

One-time setup:

```bash
brew install aws-sam-cli        # then: sam --version
# start Docker Desktop
```

Every session (with the venv active):

```bash
make local-db                   # DynamoDB Local on :8000   (stop later with: make local-db-stop)
make local-seed                 # Products table + 3 sample products
```

Invoke one function with an event file (the first run is slow while Docker pulls the Lambda image):

```bash
make local-invoke FN=GetProductFn    EVENT=events/get-product.json
make local-invoke FN=GetAllProductsFn EVENT=events/get-products-by-category.json
make local-invoke FN=CreateProductFn EVENT=events/create-product.json
make local-invoke FN=UpdateProductFn EVENT=events/update-product.json
make local-invoke FN=DeleteProductFn EVENT=events/delete-product.json
```

Or start the whole API locally and use curl:

```bash
make local-api                  # http://localhost:3000
curl localhost:3000/products/prod_123
curl "localhost:3000/products?category=Electronics"
curl -X POST localhost:3000/products -d '{"title":"Mouse","category":"Electronics","description":"Wired","price":25.5}'
```

How it fits together:

- `events/*.json` are API Gateway events generated from `tests/events.py` (`make events` rewrites them; a test fails if they drift).
- `scripts/make_local_template.py` copies the synthesized template and sets `AWS_ENDPOINT_URL_DYNAMODB`, `TABLE_NAME` and dummy credentials on every Lambda. The deployed stacks are unaffected.
- `scripts/local_dynamodb.py` creates the table exactly like the CDK stack defines it (a test checks this).
- On Apple Silicon the x86_64 Lambda image runs under emulation: it works, just more slowly. Changing a handler only needs `make local-invoke` again; changing the stack or layers also re-runs `cdk synth`, which `make local-invoke` does for you.
