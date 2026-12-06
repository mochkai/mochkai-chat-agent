# Serverless-only AWS stack under a $20/month cap

The Assistant is a public portfolio piece with spiky, low traffic, and the hard budget is $20/month (anything near it is already a red flag). So everything scales to zero: API Gateway (REST API, for throttling, CORS and response streaming) in front of a Lambda (container image) for the API, S3 Vectors for retrieval, DynamoDB on-demand with TTL for conversation checkpoints, Bedrock (Claude Haiku, Titan Embeddings v2) in `us-west-2`. Cost is further guarded by per-IP rate limits, Cloudflare Turnstile, AWS Budgets alerts and a kill switch that leaves only the Fallback Responder answering.

## Considered Options

- **ECS Fargate / App Runner**: always-on, ~$15–30/month before any LLM spend.
- **RDS Postgres + pgvector**: smallest instance ~$12–15/month; Aurora Serverless v2 scales to zero but cold starts (10–20s) are bad for chat.
- **Bedrock Knowledge Bases on OpenSearch Serverless**: ~$175+/month minimum.
- **AWS WAF rate rules**: ~$6+/month; Turnstile plus a DynamoDB counter does the job for $0.
- **Lambda Function URL instead of API Gateway**: free and streams natively, but has no throttling, request validation or usage controls in front of the function. API Gateway's cost at this traffic is pennies, so the extra layer of security is worth it.

## Consequences

Retrieval sits behind a small `VectorStore` interface so pgvector can replace S3 Vectors later if traffic or features justify the cost.
