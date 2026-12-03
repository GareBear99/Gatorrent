# VPS Allocation System - Per Client 0.00178% Pull

## Overview
The GAT Network VPS allocation system has been corrected to properly calculate the 11.33% allocation **per client** based on their individual 0.00178% bandwidth contribution, rather than from the total server throughput.

## How It Works

### Client Bandwidth Contribution
- Each connected client contributes **0.00178%** of their total bandwidth to the network
- This contribution is calculated as: `client_total_bandwidth * 0.00178%`
- Client total bandwidth = (upload_rate + download_rate) * 8 Mbps

### VPS Allocation Per Client
- The VPS server gets **11.33%** of each client's 0.00178% contribution
- Per-client VPS allocation = `client_pull * 11.33%`
- Where `client_pull = client_bandwidth * 0.00178%`

### Server-Side Calculation
The calculation happens entirely on the server side in the `api_client_heartbeat` function:

```python
# Client's total bandwidth in Mbps
client_total_mbps = (upload_rate + download_rate) * 8.0

# Client's 0.00178% pull contribution in Mbps  
client_pull_mbps = client_total_mbps * (0.00178 / 100.0)

# VPS gets 11.33% of client's pull
client_vps_allocation = client_pull_mbps * (11.33 / 100.0)

# Sum all clients for total VPS allocation
total_vps_allocation += client_vps_allocation
```

## Example Calculation

### Client 1: 15 MB/s total (5 up + 10 down)
- Total bandwidth: 15 MB/s * 8 = 120 Mbps
- Client pull: 120 Mbps * 0.00178% = 0.002136 Mbps
- VPS allocation: 0.002136 Mbps * 11.33% = 0.000242 Mbps

### Client 2: 10 MB/s total (3 up + 7 down)
- Total bandwidth: 10 MB/s * 8 = 80 Mbps
- Client pull: 80 Mbps * 0.00178% = 0.001424 Mbps
- VPS allocation: 0.001424 Mbps * 11.33% = 0.000161 Mbps

### Client 3: 6 MB/s total (2 up + 4 down)
- Total bandwidth: 6 MB/s * 8 = 48 Mbps
- Client pull: 48 Mbps * 0.00178% = 0.000854 Mbps
- VPS allocation: 0.000854 Mbps * 11.33% = 0.000097 Mbps

### Total VPS Allocation
Sum of all client contributions: 0.000242 + 0.000161 + 0.000097 = **0.0005 Mbps**

## Website Display

### Homepage VPS Card
- Shows total VPS allocation from all clients
- Displays as: "X.XXXX Mbps (11.33% of 0.00178% pull)"
- Features dark purple gradient background
- Golden text highlights for allocation values

### Stats Page
- Dedicated VPS allocation metric
- Real-time updates every 5 seconds
- Shows breakdown of client contributions

## API Response Format

```json
{
  "server_wide": {
    "total_upload": 10.0,
    "total_download": 21.0,
    "active_clients": 3,
    "vps_siphon_rate": 5.5,
    "total_vps_allocation": 0.00050015152,
    "vps_allocation_percent": 11.33,
    "client_pull_percent": 0.00178,
    "last_update": 1760045532.603891
  },
  "clients": [
    {
      "client_id": "client_1",
      "upload_rate": 5.0,
      "download_rate": 10.0,
      "client_pull_mbps": 0.002136,
      "vps_allocation_mbps": 0.000242,
      "vps_siphon_rate": 2.5,
      "egging_multiplier": 1.2
    }
  ]
}
```

## Key Differences from Previous Implementation

### Before (Incorrect)
- VPS allocation = Total server throughput * 11.33%
- All bandwidth was considered for VPS allocation
- Could result in very large VPS allocations

### After (Correct)
- VPS allocation = Sum of (Each client's 0.00178% pull * 11.33%)
- Only the contributed portion is considered
- Results in proper, proportional VPS allocations

## Benefits

1. **Fair Allocation**: Each client contributes proportionally to VPS costs
2. **Scalable**: VPS allocation grows with network size but remains proportional
3. **Transparent**: Clear calculation visible on website and API
4. **Server-Controlled**: Calculation happens server-side, preventing manipulation
5. **Real-Time**: Updates automatically as clients connect/disconnect

## Files Modified

- `vps_website_server.py` - Main server logic and calculation
- `website_static/styles.css` - VPS allocation card styling
- `website_static/stats.js` - Stats page display updates
- `test_vps_website.py` - Validation tests
- `launch_vps_website.py` - Launch script with documentation

## Testing

Run the test suite to verify correct calculation:
```bash
python3 test_vps_website.py
```

The test will show per-client breakdown and verify the total allocation matches expected values.