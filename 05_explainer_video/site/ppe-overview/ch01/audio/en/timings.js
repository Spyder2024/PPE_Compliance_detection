window.TIMINGS = {
 "b01_hook": {
  "dur": 28.728,
  "marks": {
   "batch": 2.012,
   "title": 10.111,
   "team": 21.104
  },
  "cues": [
   [
    0.1,
    "Picture a university machine shop with twenty to forty students running lathes, grinders, and arc welders at the same time."
   ],
   [
    6.766,
    "One instructor simply cannot keep eyes on every workstation."
   ],
   [
    10.111,
    "Today we are walking through a B.Tech capstone from COEP Technological University, Pune: Real-Time PPE Compliance Monitoring Using Object Tracking and Visibility-Aware Video Analytics, built by More Kshitij, Patadiya Vishesh, Tanpure Anushka, and Waghchaure Saraswati under Doctor S."
   ],
   [
    27.317,
    "S."
   ],
   [
    27.905,
    "Mohite."
   ]
  ]
 },
 "b02_problem": {
  "dur": 27.288,
  "marks": {
   "storms": 6.582,
   "waist": 12.525,
   "privacy": 20.222
  },
  "cues": [
   [
    0.1,
    "So why did a standard object detector fail in a real lab?"
   ],
   [
    3.396,
    "Three big reasons broke naive prototypes immediately."
   ],
   [
    6.582,
    "First, overhead lighting flicker and one-frame tool occlusions trigger nonstop alert storms."
   ],
   [
    12.525,
    "Second, waist-up camera angles hide students' feet, so simple absence rules spam false missing-shoe alarms."
   ],
   [
    20.222,
    "And third, saving raw unblurred snapshots or running facial recognition violates basic campus privacy."
   ]
  ]
 },
 "b03_dataset": {
  "dur": 32.064,
  "marks": {
   "raw": 4.757,
   "clean": 10.369,
   "anchors": 20.847,
   "ppe": 29.707
  },
  "cues": [
   [
    0.1,
    "To fix domain mismatch, the team dropped construction-only hardhat datasets and scanned thirty-six thousand four hundred sixty images across six industrial and laboratory sources."
   ],
   [
    10.369,
    "After polygon-to-box sanitization and SHA-256 deduplication, they kept fourteen thousand five hundred ninety-two unique images, split eighty-ten-ten per source."
   ],
   [
    20.847,
    "Then came the key design move: ten canonical classes split into four anatomical visibility anchors\u2014person, face, hands, and foot\u2014and six laboratory PPE classes."
   ]
  ]
 },
 "b04_teachers": {
  "dur": 35.904,
  "marks": {
   "bias": 4.682,
   "ta": 11.864,
   "tb": 19.793,
   "gain": 28.494
  },
  "cues": [
   [
    0.1,
    "Wait\u2014no single public dataset labels all ten of those classes, right?"
   ],
   [
    4.682,
    "Exactly."
   ],
   [
    5.81,
    "Merging them raw creates missing-label noise."
   ],
   [
    8.739,
    "So the team built a train-only two-teacher bridge."
   ],
   [
    11.864,
    "Teacher A, trained on SH17, projected missing faces, hands, and shoes onto laboratory scenes."
   ],
   [
    19.793,
    "Teacher B, trained on lab coats at zero point nine seven seven validation AP, projected aprons back onto industrial scenes, adding seven thousand eighty-nine boxes while keeping validation and test splits one hundred percent human ground truth."
   ]
  ]
 },
 "b05_hysteresis": {
  "dur": 36.888,
  "marks": {
   "comp": 6.226,
   "viol": 7.146,
   "notvis": 8.077,
   "apron": 17.697,
   "ablation": 24.327
  },
  "cues": [
   [
    0.1,
    "That is where the visibility gate comes in."
   ],
   [
    2.305,
    "At runtime, every required item resolves to one of three states: compliant, violation, or not visible."
   ],
   [
    9.057,
    "If a student's feet sit within fifteen pixels of the bottom edge or behind a lathe bed, footwear checks move to not visible instead of firing a false alarm."
   ],
   [
    17.697,
    "Expanding the apron zone to fifteen through eighty-five percent of person height also stopped false missing-coat alerts."
   ],
   [
    24.327,
    "Paired with strict logical OR checks and a two-second, seventy-five percent sliding window, alert storms dropped by ninety-eight point two four percent\u2014from two thousand six hundred sixteen down to just forty-six."
   ]
  ]
 },
 "b06_arch": {
  "dur": 36.528,
  "marks": {
   "hotpath": 3.518,
   "blur": 13.212,
   "dual": 25.883
  },
  "cues": [
   [
    0.1,
    "Now look at how it stays fast and private in production."
   ],
   [
    3.518,
    "Inside the edge worker, a drop-oldest ring buffer feeds YOLO26s and ByteTrack at four frames per second with purely anonymous track IDs."
   ],
   [
    13.212,
    "Before any frame touches disk or streams to the browser, a fifty-one by fifty-one Gaussian blur anonymizes every face\u2014with an upper twenty-five percent fallback and forty-eight-hour automatic cleanup."
   ],
   [
    25.883,
    "Even better, the exact same pipeline runs locally on an RTX 3050 workstation or remotely from a zero-GPU classroom PC over Caddy WebSocket TLS."
   ]
  ]
 },
 "b07_console": {
  "dur": 53.448,
  "marks": {
   "overview": 6.03,
   "triage": 12.072,
   "analytics": 17.44,
   "metrics": 21.508,
   "bench": 38.714
  },
  "cues": [
   [
    0.1,
    "All of that streams into a thin React and TypeScript Command Center with zero machine-learning code in the browser."
   ],
   [
    6.03,
    "Operations Overview pairs a continuous welding and machining bay with an on-demand live webcam toggle."
   ],
   [
    12.072,
    "Incident Triage gives staff blurred thumbnails, bulk actions, and offline audio chimes, while Compliance Analytics exports shift audits from SQLite WAL."
   ],
   [
    21.508,
    "On one thousand four hundred fifty-seven unseen test images, the detector reached zero point seven zero zero four mAP at zero point five\u2014including zero point nine one five on apron coats, zero point nine zero five on welding helmets, and zero point eight five five on gloves\u2014running at sixty-three point five FPS in FP32 and fifty-six point eight FPS in FP16 on an RTX 3050 using only seventy-one point three megabytes of tensor VRAM, backed by twenty-five passing unit tests."
   ]
  ]
 },
 "b08_closing": {
  "dur": 35.664,
  "marks": {
   "m2": 7.256,
   "trt": 13.653,
   "vlm": 16.753,
   "esp": 22.967,
   "end": 27.734
  },
  "cues": [
   [
    0.1,
    "The report is also upfront about remaining limits, like small feet, earmuffs, and glare on clear glasses."
   ],
   [
    7.256,
    "Next up are four concrete extensions: fine-tuning Model 2 on pre-blurred COEP workshop clips, compiling TensorRT FP16 engines, adding an asynchronous Qwen2.5-VL verification gate for borderline eyewear alerts, and driving physical ESP32 warning beacons inside welding booths."
   ],
   [
    27.734,
    "From the entire team and Doctor S."
   ],
   [
    30.062,
    "S."
   ],
   [
    30.626,
    "Mohite at COEP Technological University, Pune\u2014thanks for watching."
   ]
  ]
 }
};
