# Twitter-Style Microblogging Architecture

This note explains how a large microblogging service like Twitter (now X) is put together. It has four parts:

1. What Twitter has described publicly in its engineering blog and talks.
2. The two main read and write paths: posting a tweet, and loading a home timeline.
3. The main building blocks, with the public sources for each.
4. How the same pieces map onto AWS services.

> [!NOTE]
> Most public Twitter material is from 2010 to about 2016. The company's systems have changed since then, and some of the detail below comes from secondary write-ups rather than Twitter itself. Items marked **(unverified)** could not be confirmed from a primary source.

---

## 1) What Twitter has described publicly

| System                       | What it is                                                                                              | Source                                                                                 |
| ---------------------------- | ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| **Manhattan**                | Multi-tenant distributed key-value store. Built as an eventually consistent system that favors availability over consistency | [Manhattan: our real-time multi-tenant distributed database](https://blog.twitter.com/2014/manhattan-our-real-time-multi-tenant-distributed-database-for-twitter-scale) |
| **Finagle**                  | Protocol-agnostic RPC framework built on Netty. Services talk through asynchronous futures              | Twitter's public Finagle talks and slides                                              |
| **FlockDB**                  | Graph store for follower and following relationships                                                    | Twitter's 2010 FlockDB introduction (primary source not checked here)                  |
| **Earlybird**                | Real-time search engine built on Apache Lucene, tuned for tweet-only data                              | Twitter's public search slides                                                         |
| **Heron**                    | Stream processing system that replaced Storm inside Twitter                                             | Twitter engineering blog                                                               |

Twitter's 2013 post on record tweets-per-second and its 2016 infrastructure post are useful for scale numbers. Check the date before quoting a figure.

---

## 2) The two main paths

Twitter is mostly reads. The design puts most of the work on writes, so that reading a timeline is cheap.

### Posting a tweet (write path)

1. The client sends the tweet to the **API** tier.
2. The tweet is stored in the **tweet store** (Manhattan-style key-value storage), keyed by tweet ID.
3. The tweet ID is added to the **timeline** of each follower. The follower list comes from the **graph store** (FlockDB-style).
4. A **search indexer** reads the tweet and adds it to the real-time index (Earlybird-style).
5. Analytics, notifications, and abuse checks read the same tweet from an event stream.

### Loading a home timeline (read path)

1. The client asks the **timeline service** for the newest tweet IDs.
2. The service reads the ID list from a **cache** (Redis-style), so the timeline is already built.
3. It fetches the tweet bodies from the tweet store by ID.
4. It hydrates each tweet with the author's profile, media links, and counts, then returns the page.

---

## 3) Architecture diagram

This is a simplified, generic version. It is not Twitter's exact design.

```
                          Clients (web, mobile, API)
                                     |
                                     v
                    +----------------------------------+
                    |  DNS (Route 53)                  |
                    |  CDN (CloudFront) for media      |
                    +----------------------------------+
                                     |
                                     v
                    +----------------------------------+
                    |  API gateway / load balancer     |
                    |  auth, rate limits               |
                    +----------------------------------+
                         |                        |
          +--------------+                        +----------------+
          |                                                        |
          v                                                        v
   +-----------------+   +-----------------+           +-----------------+
   | Tweet service   |   | Timeline        |           | Search service  |
   | (write, read)   |   | service         |           | (query index)   |
   +-----------------+   +-----------------+           +-----------------+
          |                  |       ^                          ^
          |                  |       |                          |
          v                  v       |                          |
   +-----------------+  +---------+  |                  +-----------------+
   | Tweet store     |  | Timeline|  |                  | Search indexer  |
   | (key-value,     |  | cache   |  |                  | (Lucene-style)  |
   |  sharded)       |  | (Redis) |  |                  +-----------------+
   +-----------------+  +---------+  |                          ^
          |                           |                          |
          v                           |                          |
   +-----------------+         +---------------+       +-----------------+
   | Event log       |-------->| Fan-out       |       | Event log       |
   | (Kafka-style)   |         | workers       |       | consumers       |
   +-----------------+         +---------------+       +-----------------+
          |                           ^
          v                           |
   +-----------------+         +-----------------+
   | Graph store     |-------->| Follower lists  |
   | (follows)       |         +-----------------+
   +-----------------+

   Analytics, abuse detection, notifications: more consumers of the event log.
```

---

## 4) Main ideas, in plain words

| Idea                             | Why it matters                                                                                                                                 |
| -------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| **Fan-out on write**             | When someone posts, the tweet ID is pushed to each follower's timeline. Reading then costs one cache lookup                                    |
| **Hybrid fan-out** **(unverified detail)** | Accounts with very many followers are often merged in at read time instead of pushed to every timeline, because one write would touch millions of lists. Secondary sources describe this; check Twitter's own material before relying on the exact threshold |
| **Eventually consistent storage** | Manhattan favors availability. A tweet may appear for some followers a moment after others                                                 |
| **Timeline cache**               | Redis-style caches hold only recent or active users' timelines. Old entries are evicted                                                        |
| **RPC framework**               | Finagle-style frameworks handle retries, timeouts, and load balancing between services, so each team does not rebuild them                  |
| **Graph store**                  | Follow relationships are stored separately from tweets, because a graph query is different from a key lookup                                 |
| **Real-time search**             | Tweets are indexed within seconds, so search finds new posts quickly                                                                         |
| **Event streams**               | One write feeds many consumers, so search, analytics, and notifications stay out of the write path                                             |

---

## 5) How this maps to AWS

These are the usual AWS services for each block. This is a learning map, not a design Twitter uses.

| Building block         | AWS service                                              | Notes                                                                                             |
| ---------------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| DNS and CDN            | Route 53, CloudFront                                     | Media (images, video) is served from CloudFront. Network setup is in [VPC-Subnets-SecurityGroups.md](basics/VPC-Subnets-SecurityGroups.md) |
| API tier               | ALB in front of ECS on Fargate, EKS, or API Gateway      | Stateless services scale behind a load balancer                                                   |
| Tweet store            | DynamoDB                                                 | Key-value by tweet ID; scales by partition key. Global tables for multi-region writes             |
| Graph store            | Amazon Neptune, or DynamoDB with an adjacency-list design | Neptune fits graph queries; DynamoDB works if you only need "who follows whom" lookups          |
| Timeline cache         | ElastiCache (Redis)                                      | Caches each user's recent tweet IDs                                                               |
| Event log              | Amazon MSK (managed Kafka) or Kinesis Data Streams       | Feeds fan-out workers, search, and analytics from one stream                                       |
| Fan-out workers        | Lambda on the event stream, or ECS services              | Lambda is simpler for short tasks; ECS suits long-running workers                                 |
| Real-time search       | OpenSearch Service                                       | Near-real-time indexing from the event stream                                                     |
| Analytics              | Redshift, or Athena over S3                              | Reporting over exported events                                                                    |
| Media storage          | S3 with CloudFront in front                              | Images and video are uploaded to S3. Access rules are covered in [IAM](basics/IAM/)                |
| Secrets                | Secrets Manager or SSM Parameter Store                   | Naming is covered in [ARN.md](basics/ARN.md)                                                      |
| Observability          | CloudWatch, X-Ray, or OpenTelemetry                      | Latency per timeline request is the key metric                                                    |

### Multi-AZ and multi-region

- **Multi-AZ:** put caches, services, and the event log across at least two availability zones.
- **Multi-region:** DynamoDB global tables replicate writes between regions. Expect eventual consistency across regions, as Twitter's own design does.

---

## 6) Questions to ask when reading any architecture

1. Which path is more frequent, reads or writes? Design for that one.
2. Where is fan-out done, on write or on read, and what happens for the largest accounts?
3. Which data can be stale for a few seconds, and which must be exact?
4. What breaks if the cache is empty?
5. Which consumers can fall behind without hurting users?

## Sources

- [Manhattan: our real-time multi-tenant distributed database for Twitter scale](https://blog.twitter.com/2014/manhattan-our-real-time-multi-tenant-distributed-database-for-twitter-scale)
- [New Tweets per second record, and how](https://blog.twitter.com/2013/new-tweets-per-second-record-and-how)
- [The infrastructure behind Twitter: efficiency and optimization](https://blog.twitter.com/2016/the-infrastructure-behind-twitter-efficiency-and-optimization)
- Secondary write-ups on fan-out and the timeline cache (not Twitter sources; see the unverified notes above)
