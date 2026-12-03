# 250MB Partition Token Storage System

## What is real, and what is not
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


### **1. Partition Creation**
```bash
# Each client gets their own 250MB partition directory
clean_partition_{client_id}/
├── clean_storage.dat          # Pre-allocated 250MB storage file
└── clean_client_data.db       # SQLite database containing all client data
```

### **2. Token Storage Schema**
```sql
-- Token balances table in each client's partition database
CREATE TABLE token_balances (
    client_id TEXT PRIMARY KEY,
    dino_balance INTEGER DEFAULT 0,
    croc_balance INTEGER DEFAULT 0,
    last_updated REAL,
    total_eggs_hatched INTEGER DEFAULT 0,
    partition_verified BOOLEAN DEFAULT TRUE
);
```

### **3. Token Storage Flow**

#### **Client Connection**
1. Client connects with ID + Key authentication
2. System creates/validates 250MB partition (`clean_partition_{client_id}`)
3. Pre-allocates 250MB storage file (`clean_storage.dat`)
4. Creates client database (`clean_client_data.db`)
5. **Loads existing token balances** from client's partition

#### **Token Distribution**
1. Download completes → Egg hatches → Server selects provider via luck
2. **Provider gets tokens** (DINO for torrents, CROC for URLs)
3. **Tokens immediately saved to provider's 250MB partition**
4. Board-wide consensus updated with provider's new balance

#### **Token Persistence**
- **Load on connect**: `_load_client_token_balances()` restores balances
- **Save on distribution**: `_save_client_token_balances()` persists updates
- **Auto-backup**: All data stored in client's isolated 250MB partition

### **4. Partition Isolation**

```
Client A (250MB partition):
├── DINO: 150 tokens
├── CROC: 75 tokens
└── Eggs hatched: 12

Client B (250MB partition):
├── DINO: 300 tokens  
├── CROC: 200 tokens
└── Eggs hatched: 25

Client C (250MB partition):
├── DINO: 50 tokens
├── CROC: 25 tokens
└── Eggs hatched: 5
```

### **5. Key Features**

- ✅ **Isolated Storage**: Each client's tokens in their own 250MB partition
- ✅ **Client ID + Key**: Authentication required to access partition
- ✅ **Automatic Persistence**: Tokens saved immediately when awarded
- ✅ **Load on Connect**: Previous balances restored when client reconnects
- ✅ **6-Month Retention**: Inactive partitions cleaned after retention period
- ✅ **Board-Wide Consensus**: 51% validation for all token transactions

### **6. Token Award Process**

```
1. Downloader completes file
2. Server triggers egg with completion hash
3. Luck system selects provider (weighted by 0.00178% contributions)
4. Provider's egg hash validates → Provider gets tokens
5. Tokens saved to provider's 250MB partition
6. Board-wide consensus validates transaction
```

### **7. Access Control**

- **Client ID**: Must match partition directory
- **Client Key**: SHA256 hash validates ownership
- **250MB Limit**: Prevents partition bloat
- **Active 0.00178% Pull**: Required to maintain partition access

## Status (corrected)

**Partition storage: real.** Each client's token balances are stored in their
individual 250MB partition (`clean_partition_<client_id>/clean_client_data.db`),
with isolated storage per client and automatic save/load.

**Consensus validation of those balances: does not exist.** There is no
board-wide consensus check and no 51% validation of token transactions.
**Provider token distribution: no transfer occurs** — distribution only moves
a local reputation score. The 6-month retention figure is unverified against
the code (session cleanup in the code keeps 30 days).