# Written Technical Answers

## 1

A service stores user names in users.display_name. A proposed release introduces users.full_name, changes all application reads and writes to the new column, and drops display_name in the same deployment. The service uses rolling deployment, so old and new application instances run concurrently. The release must also support rollback. Explain why this release can fail and propose a safe sequence of database and application changes.

**Answer**
The problem is that the old and new applications are runing at the same time .if we delete display_name directly,the old applications will not work.it will also cause problems when rolling back.

To solve the problem, i would first add full_name and keep both columns updated, including change made by the old applications, and copy the existing data to the new column. after checking the data, i would change the applications to use full_name.once all applications are updated and rollback is no longer needed,we can delete the old column. 


## 2

Certificate details are cached for 60 seconds. Request A misses the cache and reads ACTIVE from the database. Before A writes to the cache, request B revokes the certificate, commits the database transaction, and deletes the cache entry. A then writes its stale ACTIVE value into the cache. A colleague proposes reducing the cache TTL to five seconds. Explain why this does not fix the problem. Redesign the read and revocation paths so that any read starting after B returns success cannot receive the stale ACTIVE value.

**Answer**
The problem is that request A can still write old data into the cache, even if the TTL is reduced to five seconds. 

I would read the certificate status directly from the main database instead of using the cache. request B should return success only after the database change is committed. after that, new requests can get the correct status from the database. This may increase the database load, but it is safer. 


## 3

Service A has 50 request workers. Every request to its /report endpoint calls Service B with a 100 ms timeout and up to three retries. Traffic to /report remains at 1,000 requests per second. B's latency suddenly rises from 20 ms to 2 seconds, and unrelated endpoints on A soon stop responding. Explain the chain of failure, including the effect of retries. Redesign /report so unrelated endpoints remain available, and state what /report should return when B is unhealthy.

**Answer**
The problem is that when service B becomes slow, the workers in service A have to wait longer. with three retries, one request may take up to 400 ms. the 50 workers will quickly become busy. retries also put more pressure on service B. 

I would reduce the number of retries and give /report its own limited worker pool. if B keeps failing, i would temporarily stop calling B and return HTTP 503. extra requests should be rejected early so that other endpoints can still work. 


