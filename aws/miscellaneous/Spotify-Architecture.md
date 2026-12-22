# Spotify-Style Music Streaming Architecture

This note explains how a large music streaming service like Spotify is put together. It has four parts:

1. What Spotify has described publicly in its engineering blog and talks.
2. The two main paths: playing a track, and recording listening events.
3. The main building blocks, with the public sources for each.
4. How the same pieces map onto AWS services.

> [!NOTE]
> Spotify's public engineering posts run from 2016 to 2024. Much of its platform moved to Google Cloud over those years, so the details below reflect that period, not a current design. Items marked **(unverified)** could not be confirmed from an official Spotify source.

---

## 1) What Spotify has described publicly

| System                                  | What it is                                                                                                                 | Source                                                                                                                                                       |
| --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Event Delivery Infrastructure (EDI)** | Collects events from every client and backend surface that runs Spotify code, and delivers them to consumers            | [Spotify's Event Delivery – Life in the Cloud](https://engineering.atspotify.com/2019/11/spotifys-event-delivery-life-in-the-cloud)                           |
| **Event Delivery on Google Cloud**      | The 2016 redesign that built the event system on Google Cloud managed services                                             | [Spotify's Event Delivery – The Road to the Cloud (Part III)](https://engineering.atspotify.com/2016/03/spotifys-event-delivery-the-road-to-the-cloud-part-iii) |
| **Pub/Sub consumers**                   | Autoscaled consumers read from Cloud Pub/Sub subscriptions and export to Cloud Storage                                    | [Autoscaling Pub/Sub Consumers](https://engineering.atspotify.com/autoscaling-pub-sub-consumers)                                                             |
| **Data platform**                       | Collects more than 1 trillion events per day into analytics storage                                                        | [Data Platform Explained, Part II](https://engineering.atspotify.com/2024/5/data-platform-explained-part-ii)                                                |
| **EDI migration (2021)**                | Moved the event system to a new design while it kept running. The old design made services stateful, which blocked autoscaling on Kubernetes | [Changing the Wheels on a Moving Bus](https://engineering.atspotify.com/2021/10/changing-the-wheels-on-a-moving-bus-spotify-event-delivery-migration/)      |
| **Kubernetes**                          | More than 150 clusters running over 2,800 services, per the CNCF end-user report                                           | [CNCF Spotify End User Journey Report](https://www.cncf.io/wp-content/uploads/2021/09/CNCF_Spotify_EndUser_Journey_Report.pdf)                            |
| **Backstage**                           | Open-source developer portal, used across about 500 engineering teams to catalog services and their owners                | [Google Cloud fleet management post](https://cloud.google.com/blog/ja/products/devops-sre/how-spotify-implemented-fleet-management) (Backstage is also covered in the CNCF end-user report above) |

Scale numbers come from different years. Check the date before you quote one.

**Unverified:** public write-ups describe audio delivery through a mix of CDN and peer-to-peer caching in older clients. The sources I found do not confirm the current mix, so it is left out of the diagram.

---

## 2) The two main paths

### Playing a track (read path)

1. The client asks the **metadata service** for the track, album, and playlist details.
2. It asks for a **playback license and stream URL**. The service checks the user's plan, region, and rights.
3. The client streams the audio in chunks from a **CDN edge**, which holds popular tracks close to the listener.
4. The client sends playback events back, such as start, skip, and pause.

### Recording listening events (write path)

1. The client or backend sends an event to the **collector**.
2. The collector publishes it to a **message queue** (Pub/Sub-style). Events are kept in order per topic.
3. **Consumers** read the queue. One exports raw events to object storage. Others update recommendations, royalties, and dashboards.
4. Analytics jobs run over the stored events, in batch and in near real time.

The write path is built so that a slow consumer does not slow down playback. Events wait in the queue.

---

## 3) Architecture diagram

This is a simplified, generic version. It is not Spotify's exact design.

```
                       Clients (mobile, desktop, web)
                 |                                  |
                 v                                  v
     +-----------------------+            +-----------------------+
     |  API gateway          |            |  CDN edge             |
     |  (metadata, playlists)|            |  (audio chunks)       |
     +-----------------------+            +-----------------------+
           |          |                           ^
           v          v                           | origin fetch
   +------------+  +-----------+          +----------------+
   | Metadata   |  | Playback  |--------->| Audio storage  |
   | service    |  | service   |  licence | (object store) |
   +------------+  | (rights,  |          +----------------+
        |          |  licence) |
        v          +-----------+
   +------------+        |
   | Catalog DB |        |  playback events
   | (sharded)  |        v
   +------------+  +-----------------+
                   | Event collector |
                   +-----------------+
                           |
                           v
                   +-----------------+
                   | Message queue   |  ordered topics, replay
                   | (Pub/Sub-style) |
                   +-----------------+
                     |       |       |
                     v       v       v
              +---------+ +---------+ +------------------+
              | Export  | | Reco-   | | Royalties and    |
              | to      | | mender  | | dashboards       |
              | storage | | jobs    | | (batch and       |
              +---------+ +---------+ |  near real time) |
                   |                  +------------------+
                   v
              +-------------------+
              | Data platform     |
              | (warehouse, ETL)  |
              +-------------------+

   Services run on Kubernetes clusters. Backstage holds the catalog of
   services, owners, and docs.
```

---

## 4) Main ideas, in plain words

| Idea                             | Why it matters                                                                                                                              |
| -------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| **Events as the backbone**       | Clients emit events and many systems read them, so new features can use existing data without changing the producer                       |
| **Decouple with a queue**        | Consumers read at their own pace. A slow analytics job does not slow down playback                                                          |
| **Stateless services**           | The 2021 migration note says stateful event services blocked autoscaling. Keeping services stateless lets Kubernetes scale them           |
| **Autoscaling consumers**        | Consumer count follows queue depth, so backlogs clear without manual work                                                                    |
| **Replay**                       | A stored event stream can be read again to rebuild a data set or fix a bug                                                                   |
| **Service catalog**              | With thousands of services, a catalog of owners and docs (Backstage) is needed to find who runs what                                       |
| **Edge caching for audio**       | Popular tracks are served from CDN edges, so the origin sees few repeat requests                                                              |
| **Migrations while live**        | The 2021 move replaced the event system with traffic still flowing, using a dual-run period                                                  |

---

## 5) How this maps to AWS

These are the usual AWS services for each block. This is a learning map, not a design Spotify uses.

| Building block        | AWS service                                              | Notes                                                                                                      |
| --------------------- | -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| API gateway           | API Gateway, or ALB in front of ECS or EKS               | Serves metadata and playlist requests. Network setup is in [VPC-Subnets-SecurityGroups.md](basics/VPC-Subnets-SecurityGroups.md) |
| Audio storage         | S3                                                       | Store encoded audio files. Access rules are covered in [IAM](basics/IAM/)                                  |
| Audio delivery        | CloudFront with signed URLs                              | Signed URLs enforce licence and plan checks at the edge                                                    |
| Catalog database      | Aurora PostgreSQL, or DynamoDB                           | Relational catalog in Aurora; key-value lookups by track ID in DynamoDB                                    |
| Playback and licence  | ECS on Fargate, EKS, or Lambda                           | Stateless services behind a load balancer                                                                  |
| Event collector       | API Gateway or ALB with Lambda or ECS consumers          | Validate and forward events quickly                                                                        |
| Message queue         | Amazon MSK (managed Kafka), Kinesis Data Streams, or SNS with SQS | Kafka fits ordered topics with replay; Kinesis is simpler; SNS plus SQS fits fan-out to separate queues |
| Export to storage     | Kinesis Data Firehose to S3                              | Batches events into files in S3 without custom code                                                        |
| Data platform         | S3 with Glue and Athena, or Redshift                     | Athena for queries over S3 files; Redshift for heavy warehouse workloads                                   |
| Recommendation jobs   | EMR, SageMaker, or Lambda on schedules                   | Batch training over stored events                                                                          |
| Service catalog       | Backstage on ECS or EKS                                  | Backstage is open source and runs on any Kubernetes cluster                                                 |
| Kubernetes            | EKS                                                      | Managed control plane; add node groups for workloads                                                       |
| Secrets               | Secrets Manager or SSM Parameter Store                   | Naming is covered in [ARN.md](basics/ARN.md)                                                               |
| Observability         | CloudWatch, X-Ray, or OpenTelemetry                      | Track playback start time and queue lag per consumer                                                       |

### Multi-AZ and multi-region

- **Multi-AZ:** run clusters, queues, and databases across at least two availability zones.
- **Multi-region:** S3 cross-region replication and MSK replication move data between regions. Expect lag, and design consumers to handle duplicate events.

---

## 6) Questions to ask when reading any architecture

1. Which events are the source of truth, and which systems are built from them?
2. What happens to playback if the analytics pipeline is down for an hour?
3. Can the consumers handle the same event twice?
4. How do you find the owner of a service that is failing?
5. Which parts can scale on their own, and which are stuck because they hold state?

## Sources

- [Spotify's Event Delivery – Life in the Cloud](https://engineering.atspotify.com/2019/11/spotifys-event-delivery-life-in-the-cloud)
- [Spotify's Event Delivery – The Road to the Cloud (Part III)](https://engineering.atspotify.com/2016/03/spotifys-event-delivery-the-road-to-the-cloud-part-iii)
- [Autoscaling Pub/Sub Consumers](https://engineering.atspotify.com/autoscaling-pub-sub-consumers)
- [Changing the Wheels on a Moving Bus – Spotify's Event Delivery Migration](https://engineering.atspotify.com/2021/10/changing-the-wheels-on-a-moving-bus-spotify-event-delivery-migration/)
- [Data Platform Explained, Part II](https://engineering.atspotify.com/2024/5/data-platform-explained-part-ii)
- [CNCF Spotify End User Journey Report](https://www.cncf.io/wp-content/uploads/2021/09/CNCF_Spotify_EndUser_Journey_Report.pdf)
- [Spotify fleet management, Google Cloud blog](https://cloud.google.com/blog/ja/products/devops-sre/how-spotify-implemented-fleet-management)
