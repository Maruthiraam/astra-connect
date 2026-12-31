# ASTRA Connect recovery checkpoint — navigation safety stage
# Stage: navigation safety fixes + regression tests (pre live verification)
# Date: 2026-12-31
# Branch: release/final-20261229
#
# State recovered:
# - Git: 21 modified tracked files, many untracked (tests, tools, evidence).
# - ROS processes running: connect.py (port 8787, demo), gzserver/gzclient,
#   astra_mission_navigator, astra_dashboard_bridge, rviz2.
# - 141 Python/ROS tests pass; 47 dashboard tests pass (evidence).
# - Navigation safety fixes implemented in mission_navigator.py:
#   LiDAR wait timer + bounded replanning, empty-path guard after failed peer
#   detours, unselected-robot yield exclusion, fractional destination/return
#   endpoints, conditional deadlock recovery, dashboard watchdog latch.
# - Sarvam client: hard max_calls provider limit, key never exposed to browser.
#
# Next: add destination-swap cooperative navigator regression test, run full
# test suites, run live Gazebo/RViz2/dashboard verification, complete Sarvam
# offline-fixture verification, update docs, commit verified changes only.
