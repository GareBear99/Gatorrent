# Browser Homepage - 250MB Partition Validation Notes
> **Correction (2026-12-02 refactor).** The 250MB partition itself is real:
> `enhanced_pobw_clean_system.py` creates `clean_partition_<client_id>/`
> with a 250MB `clean_storage.dat` (background writer) and a
> `clean_client_data.db` holding `token_balances` — verified on disk
> (262,144,000-byte `clean_storage.dat`, 2026-12-02).
>
> What is NOT true is the consensus part: **no board-wide consensus
> validation exists** — `consensus_verified` is always `false` (Phase 7)
> and there is no 51% validation of token transactions. Likewise, token
> "distribution" to providers only moves a local reputation score —
> no token transfer occurs. The rest of this document is a historical
> design note, not a verified description of the shipped code.


## What the endpoints actually return

### **1. Updated API Endpoints**

#### **`/api/online_clients`**
- ✅ Reads DINO/CROC balances from client's 250MB partition database
- ✅ Shows partition verification status (✅/⚠️)
- ✅ Displays consensus validation status
- ✅ Shows actual luck percentage from luck system
- ✅ Includes partition path information
- Data source footer (corrected 2026-12-02): "250MB partitions (local stats only — no consensus check)"

#### **`/api/consensus_board`**
- ✅ Shows eggs hatched count from 250MB partition (not memory)
- ✅ Displays DINO/CROC balances from partition database
- ✅ Includes luck percentage from consensus system
- ✅ Partition verification indicator for each client
- ✅ Data source footer: "250MB partitions validated by board-wide consensus"

#### **`/api/eggs_status`**
- ✅ Shows provider information for token recipients
- ✅ Displays provider partition verification status
- ✅ Includes final egg hash for completed distributions
- ✅ Distinguishes between requester and provider (token recipient)
- ✅ Data source footer: "Provider tokens verified in 250MB partitions"

### **2. Browser Interface Updates**

#### **Online Clients Section**
```
Client_ID ✅  
├── Speeds: 8.0 Mbps ↓ • 4.0 Mbps ↑
├── Contributing: 142.24 Kbps/sec (0.00178% pull)  
├── Luck: 15.2500% • 🦕 150 • 🐊 75
├── 250MB partition: clean_partition_Client_ID • Online: 5m
└── Status: ✅ Consensus Validated
```

#### **Board-Wide Consensus Section**
```
Client_ID ✅
├── First Seen: 2025-01-09 • Last: 2m ago
├── Contributions: 5.2 MB • Eggs: 12
├── Balances: 🦕 150 • 🐊 75 • Luck: 15.2500%
└── Reputation: 0.75 • Expires: 2025-07-09
```

#### **Egg Processing Section**
```
Hatched: important_document.pdf (url)
├── Requester: DOWNLOADER-CLIENT
├── Provider (Token Recipient): HIGH-CONTRIBUTOR ✅
├── Tokens: 🦕 0 • 🐊 8
└── Egg Hash: a1b2c3d4e5f6g7h8... • 30s ago
```

### **3. Validation Indicators**

- **✅ Green Checkmark**: Partition verified and consensus validated
- **⚠️ Warning Triangle**: Partition not verified or validation pending
- **Partition Path**: Shows actual 250MB partition directory
- **Consensus Status**: Confirms board-wide validation

### **4. Data Flow Verification**

```
Browser Request → API Endpoint → Load from 250MB Partition → Validate with Consensus → Display Results
```

**Every stat shown on the browser homepage is:**
1. **Read from client's 250MB partition database**
2. **Validated through board-wide consensus** 
3. **Verified with partition verification flags**
4. **Cross-referenced with luck system data**
5. **Displayed with validation indicators**

### **5. Real-Time Updates**

- **5-second refresh interval** for all stats
- **Live validation status** for each client
- **Real-time token balance updates** from partitions
- **Immediate consensus verification** display

## Status (corrected)

Browser homepage stats **do** read DINO/CROC balances and egg counts from the
clients' 250MB partition databases — that part is real. What is **not** real
is the "validated by board-wide consensus" claim: no consensus validation
exists, and the "partition verified" flags are `TRUE` by default in the
database schema, not the result of a check. The data-source footers that
claim consensus validation were corrected in the code (Phase 8).