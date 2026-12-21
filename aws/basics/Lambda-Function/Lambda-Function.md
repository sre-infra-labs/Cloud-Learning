# Lambda-Function

AWS Lambda is a serverless computing service that lets you run code in response to events without managing servers.

You just upload your code, and AWS automatically handles the rest, scaling as needed and only charging for the time your code runs.

## Event-Driven Execution

- Lambda is an event-driven service, meaning that it runs your code in response to certain triggers or events.

- These events can come from many different AWS services like:
  - S3 (file uploads),
  - DynamoDB (database changes),
  - API Gateway (HTTP requests),
  - CloudWatch (scheduled events), etc.

## Lambda Function Usage Cases

- **Image Processing**: Let's say users upload images to your app. You can set up Lambda to automatically resize, compress, or even apply filters to each image as it's uploaded.

- **Data Transformation**: If you need to clean up or process data before storing it in a database, a Lambda function can handle that transformation automatically.

- **Real-Time Notifications**: If an event happens, like a new user signing up, you can use Lambda to trigger an email, SMS, or other notifications instantly.

## Features

- **Automatic Scaling**: Lambda scales automatically by running more copies of your function as requests come in, from a few invocations to thousands per second, with no servers to manage.

- **Pay-Per-Use Billing**: You are charged only for the number of requests and the compute time your code uses, billed in 1 ms increments.

- **Configurable Memory**: You choose memory from 128 MB to 10,240 MB, and CPU power scales with the memory you select.

- **Concurrency Controls**: Reserved concurrency limits how many copies of a function can run at once, and provisioned concurrency keeps copies initialized in advance to reduce cold starts.

- **Multiple Runtimes**: Lambda supports languages such as Node.js, Python, Java, Go, .NET, and Ruby, and custom runtimes for others.

- **Container Image Support**: You can package a function as a container image up to 10 GB.

- **Layers**: Layers let you share libraries and dependencies across multiple functions.

- **Versions and Aliases**: Versions give you immutable snapshots of a function, and aliases point to a version, such as `prod` or `dev`.

- **Environment Variables**: You can pass configuration to your function without changing its code.

- **VPC Access**: A function can connect to resources inside an Amazon VPC, such as an RDS database.

- **Monitoring and Logging**: Lambda sends logs and metrics to Amazon CloudWatch automatically.

- **Destinations and Dead-Letter Queues**: You can route the results or failures of asynchronous invocations to services such as SQS, SNS, EventBridge, or Lambda.

## Limitations and Considerations

- **Execution Time Limit**: Lambda functions can only run for a maximum of 15 minutes. If you need longer-running tasks, Lambda might not be the best choice.

- **Stateless**: Lambda functions don't keep state between invocations, so they're best for tasks that don't require long-term memory.

- **Cold Start Delays**: If a Lambda function hasn't run in a while, there's sometimes a slight delay, called a "cold start", when it starts up. This can add a little latency, but AWS provides ways to mitigate it for critical functions.


## Example 01: [S3 change notifier (Lambda + Gmail SMTP)](./s3-change-notifier/README.md)



