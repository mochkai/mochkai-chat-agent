# AWS CDK in Python instead of Terraform

Infrastructure is defined with AWS CDK in Python even though the Owner already knows Terraform. The project is primarily a learning exercise: CDK is the new skill being learned, and writing it in Python keeps the whole repo in one language that the Owner is also learning. Terraform's multi-cloud portability isn't needed here, since the stack is AWS-only by design (see ADR-0001).
