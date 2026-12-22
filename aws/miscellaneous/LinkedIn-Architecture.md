# LinkedIn-Style Website Architecture

This note explains how a large professional social network like LinkedIn is put together. It has three parts:

1. What LinkedIn has described publicly in its engineering blog.
2. A generic request flow, so you can follow one page load through the system.
3. How the same building blocks map onto AWS services.

> [!NOTE]
> LinkedIn's public write-ups date from 2012 to about 2022. Systems change, so treat the names and details below as a snapshot, not the current production design.

---

## 1) What LinkedIn has described publicly

### How the system grew

LinkedIn's engineering blog describes a sequence of changes, which is common for large sites:

| Stage  | What changed                                                                                                  |
| ------ | ------------------------------------------------------------------------------------------------------------- |
| Start  | One large application backed by one relational database                                                       |
| Split  | Read traffic moved to replicas, and features moved into separate services                                     |
| Scale  | Data was sharded across many database hosts, and services were built to call each other over RPC              |
| Async  | Events were moved onto a message log (Kafka) so services could work without waiting on each other              |
| Cloud  | Parts of the stack moved to a public cloud (Microsoft Azure, announced in 2019)                               |

Source: [A Brief History of Scaling LinkedIn](https://engineering.linkedin.com/architecture/brief-history-scaling-linkedin)

### Main building blocks

| Layer                                | Publicly described system   | Role                                                                                                                  |
| ------------------------------------ | --------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| API framework                        | **Rest.li**                 | A framework that standardizes how stateless REST services are written and called                                      |
| Service discovery and load balancing | **D2** (Dynamic Discovery)  | Finds healthy service instances and spreads requests across them                                                      |
| Document store                       | **Espresso**                | In-house, multi-tenant distributed document database used by many product teams                                       |
| Derived data                         | **Venice**                  | Stores computed data, fed by streams                                                                                  |
| Message log                          | **Kafka**                   | Durable, ordered log that many systems read from; Kafka was created at LinkedIn                                       |
| Stream processing                    | **Samza**                   | Processes Kafka streams in real time                                                                                  |
| Analytics store                      | **Pinot**                   | Columnar OLAP store for fast queries over large data, open-sourced by LinkedIn                                        |
| Cloud                                | **Microsoft Azure**         | 2019 announcement of a multi-year migration; later sources say the full migration was paused in 2022 while some workloads stayed on Azure |

Sources:
- [Introducing Espresso](https://engineering.linkedin.com/espresso/introducing-espresso-linkedins-hot-new-distributed-document-store)
- [Kafka Ecosystem at LinkedIn](https://engineering.linkedin.com/blog/2016/04/kafka-ecosystem-at-linkedin)
- [Running Kafka At Scale](https://engineering.linkedin.com/kafka/running-kafka-scale)
- [LinkedIn Data Infrastructure team](https://engineering.linkedin.com/teams/data/data-infrastructure)

Scale numbers from the same sources, such as "over 100 billion Rest.li calls per day", are old. Check the source's date before quoting them.

---

## 2) Architecture diagram

This is a simplified, generic version of a professional network. It is not LinkedIn's exact design.

```
                          Users (web, mobile apps)
                                     |
                                     v
                    +----------------------------------+
                    |  DNS (Route 53)                  |  name -> edge
                    +----------------------------------+
                                     |
                                     v
                    +----------------------------------+
                    |  CDN / Edge (CloudFront)         |  static assets, cached pages
                    |  WAF, DDoS protection            |
                    +----------------------------------+
                                     |
                                     v
                    +----------------------------------+
                    |  API gateway / load balancer     |  auth, rate limits, routing
                    +----------------------------------+
                                     |
          +------------+-------------+-------------+------------+
          |            |                           |            |
          v            v                           v            v
   +-----------+ +-----------+               +-----------+ +-----------+
   | Profile   | | Feed      |   ...         | Messaging | | Jobs      |   stateless
   | service   | | service   |               | service   | | service   |   microservices
   +-----------+ +-----------+               +-----------+ +-----------+
        |             |                           |             |
        |             +---------------+-----------+             |
        v                             v                         v
   +-----------+               +---------------+           +------------+
   | Cache     |               | Message log   |           | Search     |
   | (Redis)   |               | (Kafka)       |           | index      |
   +-----------+               +---------------+           +------------+
        |                        |         |                     ^
        v                        v         v                     |
   +-----------+        +--------------+  +------------------+    |
   | Primary   |        | Stream jobs  |  | Analytics store  |----+
   | database  |        | (Samza/Flink)|  | (Pinot/Redshift) |  indexing
   | (sharded) |        +--------------+  +------------------+
   +-----------+               |
        ^                      v
        |              +---------------+
        +--------------| Derived data  |
          writes       | (Venice-like) |
                       +---------------+

   Media (photos, resumes, videos) --> object storage (S3) --> CDN
```

---

## 3) A request, step by step

Example: a member opens another member's profile page.

1. **DNS:** the browser resolves `www.example.com` to the edge network.
2. **Edge:** the CDN serves static files (JavaScript, CSS, images) from a nearby cache. The request for profile data goes through to the origin.
3. **Gateway:** the gateway checks the session cookie or token, applies rate limits, and routes the request to the profile service.
4. **Profile service:** it is stateless. It reads the member's profile from the cache first. On a miss, it reads from the sharded database, which holds data for that member ID.
5. **Other data:** the page also needs connection counts, job titles, and recommendations. Each comes from a separate service, and the page assembler combines the results.
6. **Response:** the page is returned. Static parts are cached so the next visit is faster.

Writes take a different path. When a member edits a profile:

1. The profile service writes to the primary database for that member's shard.
2. The change is written to the message log (Kafka) as an event, such as `ProfileUpdated`.
3. Consumers read the event and update the search index, the analytics store, the cache, and any derived data sets. None of them block the original request.

This split between synchronous reads and asynchronous updates is the main idea behind the design.

---

## 4) Main ideas, in plain words

| Idea                      | Why it matters                                                                                                                 |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| **Stateless services**    | Any instance can serve any request, so you scale by adding instances behind a load balancer                                   |
| **Sharding**              | One database cannot hold all members, so data is split by member ID across many hosts                                         |
| **Caching**               | Most reads hit memory, not the database. Cache misses still must be handled correctly                                         |
| **Message log (Kafka)**   | Events are stored in order and can be replayed. New consumers can read history                                                |
| **Eventual consistency**  | After a write, some views update a few seconds later. Some features need stronger guarantees and read from the primary       |
| **Derived data**          | Search, analytics, and feeds are built from events, so they can be rebuilt if they break                                      |
| **Multi-region**          | Users are served from a nearby region. Data is replicated between regions, and failover is rehearsed                          |
| **Observability**         | Metrics, logs, and traces show which service is slow. Without them, large systems are hard to debug                          |

---

## 5) How this maps to AWS

These are the usual AWS services for each block. This is a learning map, not a design LinkedIn uses.

| Building block      | AWS service                                              | Notes                                                                                                   |
| ------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- |
| DNS                 | Route 53                                                 | Records and health checks. Network setup is in [VPC-Subnets-SecurityGroups.md](basics/VPC-Subnets-SecurityGroups.md) |
| CDN and edge       | CloudFront                                               | Caches static files and can serve API responses. WAF attaches here                                      |
| Load balancing      | Application Load Balancer (ALB)                          | Routes HTTP to services across availability zones                                                      |
| Stateless services  | ECS on Fargate, EKS, or Lambda                           | Containers for long-running services; Lambda for short event handlers                                   |
| Service discovery   | ECS Service Connect, Cloud Map, or EKS DNS               | Lets services find each other without hard-coded IPs                                                    |
| Primary database    | Aurora (PostgreSQL or MySQL)                             | Relational, with read replicas. Shard by application logic or use several clusters                      |
| Wide key-value data | DynamoDB                                                 | Scales by partition key; good for profile lookups and feeds                                             |
| Cache               | ElastiCache (Redis)                                      | Hot data in memory                                                                                      |
| Message log         | Amazon MSK (managed Kafka) or Kinesis Data Streams       | MSK fits Kafka-based designs; Kinesis is simpler if Kafka features are not needed                       |
| Stream processing   | Managed Service for Apache Flink, or Lambda on an event source | Builds derived data and real-time counts                                                          |
| Search              | OpenSearch Service                                       | Full-text search over profiles and jobs                                                                 |
| Analytics           | Redshift, or Athena over S3                              | Reports and dashboards                                                                                  |
| Media storage       | S3, with CloudFront in front                             | Photos, resumes, videos. Bucket access is covered in [IAM](basics/IAM/)                                |
| Secrets             | Secrets Manager or SSM Parameter Store                   | Database passwords and API keys. Naming is covered in [ARN.md](basics/ARN.md)                          |
| Permissions         | IAM roles for each service                               | Each service gets its own role with least privilege                                                     |
| Observability       | CloudWatch, X-Ray, or OpenTelemetry                      | Metrics, logs, and traces                                                                               |

### Multi-AZ and multi-region

- **Multi-AZ:** run each service and database across at least two availability zones. Aurora and ALB do this for you when configured.
- **Multi-region:** Aurora Global Database, DynamoDB global tables, or S3 cross-region replication move data between regions. Failover is a design choice, not automatic.

---

## 6) Questions to ask when reading any architecture

1. Where does a request enter, and what checks happen first?
2. Which data is read on the hot path, and which is written asynchronously?
3. What happens if one service, one shard, or one region fails?
4. Which system is the source of truth, and which ones are derived?
5. How do teams deploy a change without taking the site down?

## Sources

- [A Brief History of Scaling LinkedIn](https://engineering.linkedin.com/architecture/brief-history-scaling-linkedin)
- [Introducing Espresso](https://engineering.linkedin.com/espresso/introducing-espresso-linkedins-hot-new-distributed-document-store)
- [Kafka Ecosystem at LinkedIn](https://engineering.linkedin.com/blog/2016/04/kafka-ecosystem-at-linkedin)
- [Running Kafka At Scale](https://engineering.linkedin.com/kafka/running-kafka-scale)
- [LinkedIn Data Infrastructure team](https://engineering.linkedin.com/teams/data/data-infrastructure)
