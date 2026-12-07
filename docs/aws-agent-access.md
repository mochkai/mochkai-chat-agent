# AWS access and CDK conventions

AWS access for coding agents is managed at account level in the private repo [`mochkai/aws-platform`](https://github.com/mochkai/aws-platform), which is shared by all projects. This page only covers what this project needs from it, and the rules its CDK app must follow so that the scoped permissions work.

## The agent profile

Agents use the AWS profile `claude-agent-mochkai`. It assumes the role `mochkai-agent` (1-hour credentials, `us-west-2`) from the shared `claude-agent` user. The role can:

- invoke the Bedrock models this project uses (Claude Haiku/Sonnet 5.5 and Titan Text Embeddings v2);
- read and write data in this project's S3 Vectors, DynamoDB, SSM parameters (without decrypting SecureStrings) and Lambda logs;
- read the `Mochkai*` CloudFormation stacks and the account's spend;
- deploy with CDK through this project's own bootstrap (qualifier `mochkai`).

Run agent commands with `AWS_PROFILE=claude-agent-mochkai`. Agents never use admin or root profiles. Changing the role's permissions is a PR in `aws-platform`, deployed by the Owner.

## Rules for the CDK app (#6 onwards)

CloudFormation deploys this project with the scoped `mochkai-cfn-execution` policy, not `AdministratorAccess`. Deploys only succeed if the app follows these rules:

- **Bootstrap qualifier:** every stack uses `DefaultStackSynthesizer(qualifier="mochkai")`, and `cdk.json` sets `"toolkitStackName": "CDKToolkit-mochkai"` and the context `"@aws-cdk/core:bootstrapQualifier": "mochkai"`. The project is bootstrapped separately, so its bootstrap roles and execution policy are its own.
- **Stack names** start with `Mochkai` (e.g. `MochkaiDataStack`), so generated role and function names match `Mochkai*`.
- **Named resources** start with `mochkai-`: DynamoDB tables, S3 Vectors buckets, SNS topics, budgets and Lambda functions (their log groups are `/aws/lambda/mochkai-*`). SSM parameters live under `/mochkai/`.
- **Permissions boundary** on every role: `iam.PermissionsBoundary.of(app).apply(iam.ManagedPolicy.from_managed_policy_name(app, "Boundary", "mochkai-permissions-boundary"))`. The execution policy refuses to create a role without it.
- **API Gateway:** set `cloud_watch_role=False` on the REST API. The default creates an account-wide role that the execution policy does not allow.
- **No customer-managed policies:** use inline policies (CDK's default) or AWS-managed ones such as `AWSLambdaBasicExecutionRole`. The execution policy cannot create managed policies.

When a deploy fails with `AccessDenied`, report the missing action and resource. The fix is a PR in `aws-platform`, not a workaround here.
