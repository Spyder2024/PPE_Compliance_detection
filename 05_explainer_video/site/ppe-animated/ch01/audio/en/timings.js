window.TIMINGS = {
 "s01_problem": {
  "dur": 18.504,
  "marks": {
   "storms": 5.632,
   "bench": 8.825,
   "privacy": 14.406
  },
  "cues": [
   [
    0.1,
    "Plugging a raw object detector into workshop CCTV creates three immediate failures."
   ],
   [
    5.632,
    "Single-frame flicker triggers thousands of alert storms."
   ],
   [
    8.825,
    "Whenever a worker stands waist-up behind a lathe bench, the system falsely flags missing shoes."
   ],
   [
    14.406,
    "And storing raw frames exposes unblurred worker faces on disk."
   ]
  ]
 },
 "s02_taxonomy": {
  "dur": 23.496,
  "marks": {
   "anchors": 2.426,
   "ppe": 11.3,
   "funnel": 12.76,
   "teachers": 16.585,
   "vault": 20.867
  },
  "cues": [
   [
    0.1,
    "The fix starts with how we label the scene."
   ],
   [
    2.426,
    "We unified six datasets into ten classes, separating four anatomical visibility anchors\u2014person, face, hands, and feet\u2014from six PPE items."
   ],
   [
    12.76,
    "After deduplicating fourteen thousand five hundred ninety-two images, two specialized teachers filled seven thousand eighty-nine missing training labels, never touching human validation or test data."
   ]
  ]
 },
 "s03_logic": {
  "dur": 22.272,
  "marks": {
   "guard": 3.924,
   "or_logic": 11.968,
   "window": 16.807,
   "counter": 19.79
  },
  "cues": [
   [
    0.1,
    "At inference time, visibility gating prevents false alarms."
   ],
   [
    3.924,
    "When legs are cut off within fifteen pixels of the frame edge or hidden behind a bench, footwear is marked not visible\u2014never a violation."
   ],
   [
    11.968,
    "Across every visible body part, strict logical OR catches any missing item, while a two-second, seventy-five-percent sliding window cuts alert storms by ninety-eight percent."
   ]
  ]
 },
 "s04_pipeline": {
  "dur": 22.8,
  "marks": {
   "buffer": 3.367,
   "blur": 10.854,
   "metrics": 17.018
  },
  "cues": [
   [
    0.1,
    "Privacy and speed are built straight into the hot path."
   ],
   [
    3.367,
    "A drop-oldest buffer feeds YOLO26s and ByteTrack, assigning anonymous track IDs with zero facial recognition."
   ],
   [
    10.854,
    "Before a single byte hits disk or network, a fifty-one-by-fifty-one Gaussian blur masks every face."
   ],
   [
    17.018,
    "Running on a commodity RTX 3050, it reaches sixty-three point five frames per second."
   ]
  ]
 },
 "s05_deploy": {
  "dur": 17.304,
  "marks": {
   "local": 1.709,
   "cloud": 4.989,
   "close": 10.83
  },
  "cues": [
   [
    0.1,
    "The same architecture runs either fully offline on a local GPU workstation, or streams from a zero-GPU lab PC over an encrypted WebSocket tunnel to a cloud GPU."
   ],
   [
    10.83,
    "Decoupling edge vision from alerting turns raw CCTV into reliable, privacy-first safety monitoring."
   ]
  ]
 }
};
