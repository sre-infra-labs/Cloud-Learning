# Instagram-Style Photo Sharing Architecture

This note explains how a large photo and video sharing service like Instagram is put together. It has four parts:

1. What Instagram has described publicly, mostly from its engineering blog around 2011–2012.
2. The two main paths: uploading a photo, and loading a feed.
3. The main building blocks, including the sharded ID scheme.
4. How the same pieces map onto AWS services.

> [!NOTE]
> Instagram's most detailed public write-up is from 2011–2012, when it ran on Django and PostgreSQL. Its systems have changed a lot since then, and parts of the platform now run inside Meta's infrastructure. Items marked **(unverified)** could not be confirmed from a primary source.

---

## 1) What Instagram has described publicly

| Topic                    | What Instagram has said                                                                                                          | Source                                                                                                         |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Application stack        | The application ran on Django, with PostgreSQL as the main database                                                              | Instagram engineering mirror on Django and PostgreSQL (secondary source; see the Sources list)               |
| Sharding                 | Data was partitioned horizontally across many PostgreSQL shards, with logical shards inside each physical database               | [Sharding & IDs at Instagram](https://instagram-engineering.com/1cf5a71e5a5c)                                 |
| IDs                      | IDs are roughly time-sortable and fit in 64 bits, so they are small in indexes and in Redis                                      | [Sharding & IDs at Instagram](https://instagram-engineering.com/1cf5a71e5a5c)                                 |
| Scaling tips             | Practical Postgres advice from the team, such as keeping indexes small and running background work separately                   | [Handling Growth with Postgres: 5 Tips From Instagram](https://instagram-engineering.com/handling-growth-with-postgres-5-tips-from-instagram-d5d7e7ffdfcb) |
| Cassandra, Redis, Celery | Earlier posts mention other stores and task queues. Details of their use in production **(unverified)**                          | Not confirmed from a primary source                                                                            |

Instagram's 2011 sharding post is the best primary source for the ID scheme. Read it directly before relying on the exact bit layout below.

---

## 2) The two main paths

### Uploading a photo (write path)

1. The app uploads the image to the **upload service**.
2. The service writes the original file to **object storage**, and creates a record with a new sharded ID.
3. Background **workers** resize the image into several sizes, strip metadata, and run content checks.
4. The resized files are written to object storage and served through the **CDN**.
5. The post record is written to the **sharded database**, and a post event goes to a queue.
6. Feed fan-out workers and search indexers read the event.

### Loading a feed (read path)

1. The app asks the **feed service** for the next page of posts.
2. The service reads a list of post IDs from a **cache** for that user.
3. It loads post records from the sharded database by ID, and the media URLs point at the **CDN**.
4. It adds author details, like counts, and whether the viewer already liked each post.
5. The page is returned. The app loads images from the CDN in parallel.

---

## 3) Architecture diagram

This is a simplified, generic version. It is not Instagram's exact design.

```
                       Clients (mobile apps, web)
                                  |
                                  v
                 +-----------------------------------+
                 |  DNS  +  CDN (media, cached API)  |
                 +-----------------------------------+
                                  |
                                  v
                 +-----------------------------------+
                 |  API gateway / load balancer      |
                 |  auth, rate limits                |
                 +-----------------------------------+
                    |                 |             |
         +----------+        +--------+       +-----+------+
         v                   v                v            v
  +-------------+    +-------------+    +-------------+  +-------------+
  | Upload      |    | Feed        |    | Likes and   |  | Search and  |
  | service     |    | service     |    | comments    |  | explore     |
  +-------------+    +-------------+    +-------------+  +-------------+
         |                  |                  |                |
         v                  v                  v                |
  +-------------+    +-------------+    +-------------+          |
  | Object      |    | Feed cache  |    | Sharded     |<---------+
  | storage     |    | (Redis)     |    | database    |  reads
  | (originals) |    +-------------+    | (PostgreSQL)|
  +-------------+           ^           +-------------+
         |                  |                  |
         v                  |                  v
  +-------------+           |           +-------------+
  | Image       |-----------+           | Post event  |
  | workers     |  metadata             | queue       |
  | (resize,    |                       +-------------+
  |  checks)    |                              |
  +-------------+                              v
         |                         +-------------------------+
         v                         | Fan-out workers, search |
  +-------------+                  | indexer, analytics      |
  | Resized     |                  +-------------------------+
  | media (S3)  |----> CDN
  +-------------+
```

---

## 4) The sharded ID scheme

Instagram's 2011 post describes generating IDs inside the database, so no central ID server is needed and shards can create IDs on their own. The layout described by secondary sources is:

```
 | 41 bits: milliseconds since a custom epoch | 13 bits: shard ID | 10 bits: sequence |
   (sortable by time)                            (which shard made it)  (per-shard counter)
```

Why this matters:

- **Sortable:** newer IDs are larger, so the database can sort by ID instead of a separate timestamp column.
- **64 bits:** half the size of a UUID, so indexes stay small and fit more rows in memory.
- **Shard inside the ID:** given an ID, the code knows which shard holds the row, with no lookup table.
- **No central service:** each shard generates its own IDs, so there is no single point of failure.

> [!NOTE]
> The bit layout above comes from secondary sources. Check the original 2011 "Sharding & IDs at Instagram" post before using these exact numbers.

---

## 5) Main ideas, in plain words

| Idea                               | Why it matters                                                                                                                       |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| **Sharding by user**               | A user's photos live on one shard, so profile pages need one query                                                                    |
| **Time-sortable 64-bit IDs**       | Sorting and paging are cheap, and IDs fit in memory                                                                                  |
| **Media separate from metadata**   | Photos are large and served by CDN. The database only stores small records and URLs                                                 |
| **Async image processing**         | Resizing takes time, so the upload returns first and workers finish the rest                                                          |
| **Feed cache**                     | Each user's feed is a list of IDs in Redis-style memory, so a feed page needs few database reads                                      |
| **Eventual consistency for counts** | Likes and follower counts can lag a little. Exact values are not needed for every view                                              |
| **Small team, managed services**   | The 2012 team kept the system small by using well-known tools (Django, Postgres, Redis) and automating operations                    |

---

## 6) How this maps to AWS

These are the usual AWS services for each block. This is a learning map, not a design Instagram uses.

| Building block      | AWS service                                              | Notes                                                                                                    |
| ------------------- | -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| DNS and CDN         | Route 53, CloudFront                                     | Media and resized images are served from CloudFront. Network setup is in [VPC-Subnets-SecurityGroups.md](basics/VPC-Subnets-SecurityGroups.md) |
| API tier            | ALB in front of ECS on Fargate, or API Gateway           | Stateless Django or other app servers scale behind the load balancer                                     |
| Original media      | S3                                                       | Upload with presigned URLs, so the app never handles AWS keys. Access rules are in [IAM](basics/IAM/)     |
| Image workers       | Lambda triggered by S3 events, or ECS tasks from SQS     | Lambda for short resize jobs; ECS for longer jobs                                                         |
| Sharded database    | Aurora PostgreSQL, one cluster per shard range           | Keeps the Postgres model Instagram used. Shard routing is in the application                             |
| Sharded ID          | A DB function (as in Instagram's design), or a service   | Or use Aurora sequences per shard. Compare with the bit layout above                                      |
| Feed and session cache | ElastiCache (Redis)                                  | Holds feed ID lists and session data                                                                     |
| Event queue         | SQS, or Amazon MSK for Kafka-style fan-out               | SQS is simpler for worker queues; MSK fits many consumers reading one stream                             |
| Search and explore  | OpenSearch Service                                       | Index posts and hashtags from the event stream                                                           |
| Secrets             | Secrets Manager or SSM Parameter Store                   | Database credentials per shard. Naming is in [ARN.md](basics/ARN.md)                                      |
| Observability       | CloudWatch, X-Ray, or OpenTelemetry                      | Track upload-to-visible time and feed latency                                                             |

---

## 7) Questions to ask when reading any architecture

1. What is the shard key, and what happens when one user has far more data than others?
2. How does a client get the ID of a new object, and how is the ID sorted?
3. Which work happens during the request, and which happens afterwards?
4. Which data is served from a CDN, and how long can it be cached?
5. What breaks if the feed cache is cold?

## Sources

- [Sharding & IDs at Instagram](https://instagram-engineering.com/1cf5a71e5a5c)
- [Handling Growth with Postgres: 5 Tips From Instagram](https://instagram-engineering.com/handling-growth-with-postgres-5-tips-from-instagram-d5d7e7ffdfcb)
- [How Instagram Sharded PostgreSQL With 2.5 Engineers](https://haiderzdbre.substack.com/p/how-instagram-sharded-postgresql-with-2-engineers) (secondary)
- [Instagram on sharding PostgreSQL, PostgreSQL mailing list](https://www.postgresql.org/message-id/f36e25e53f58a9fb24e564debbbe19aa%40israel.diaspora.gen.nz) (secondary)
