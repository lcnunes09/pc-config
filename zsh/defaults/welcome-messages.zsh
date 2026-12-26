# Time-based welcome messages (24-hour clock).
# Edit the strings below — each slot picks one message at random per session.

_pc_welcome_pick() {
  local -a messages=("$@")
  print -r -- "${messages[RANDOM % ${#messages} + 1]}"
}

_pc_welcome_message_for_hour() {
  local h
  h=$(date +%-H 2>/dev/null || date +%H | sed 's/^0//')

  if (( h >= 0 && h < 2 )); then
    _pc_welcome_pick \
      "The world is quiet — your best ideas might not be. Ship one small thing, then rest." \
      "Late-night focus is rare. Use it for one meaningful win, then close the laptop."

  elif (( h >= 2 && h < 5 )); then
    _pc_welcome_pick \
      "Still going? That is real dedication. Pick one tiny task and finish it clean." \
      "Deep night, deep work — if you are here, make the next hour count."

  elif (( h >= 5 && h < 8 )); then
    _pc_welcome_pick \
      "You are up before the noise. The day is yours — start with the one thing that matters." \
      "Early momentum beats late panic. Stack a quick win while the world wakes up."

  elif (( h >= 8 && h < 13 )); then
    _pc_welcome_pick \
      "Peak focus hours. Go deep on what moves the needle — you have got this." \
      "Morning energy is gold. Turn it into progress before the day gets loud."

  elif (( h >= 13 && h < 17 )); then
    _pc_welcome_pick \
      "Afternoon grind — stay steady. You are closer to done than it feels." \
      "Keep the rhythm. Consistency today beats a perfect plan tomorrow."

  elif (( h >= 17 && h < 20 )); then
    _pc_welcome_pick \
      "Golden hour to wrap up. Finish one thing well and own the day." \
      "Wind down with intention — tie off loose ends and feel the win."

  else
  # 20:00–23:59
    _pc_welcome_pick \
      "Evening mode: recharge, reflect, or build something small — all count." \
      "The day did its part. Rest guilt-free, or create something you are proud of."
  fi
}
