# Datasets, annotation and licences

> The build environment had no access to dataset hosts, so **no dataset is bundled and none of the sources below was licence-checked by me.**
> Open each dataset page and read its licence/terms *before* downloading or using it for your project.

## What each model needs
| Model | Labelled data needed | Script |
|---|---|---|
| Vehicle detector (optional fine-tune) | images + YOLO boxes: 0 car, 1 motorcycle, 2 bus, 3 truck | `prepare_dataset.py frames / yolo-split`, `train_vehicle.py` |
| Accident temporal model | videos labelled `accident` (+ the second the accident starts) or `normal` | `prepare_dataset.py accident`, `train_accident.py` |
| Severity classifier | accident events labelled minor / moderate / severe + event time | `prepare_dataset.py severity`, `train_severity.py` |

The pretrained COCO YOLO26n already detects the four vehicle classes, so fine-tuning is only needed if accuracy on *your* cameras is poor (top-down, night, fisheye views are typical problems - see "Known limitations" in the README).

## Candidate public sources (verify licences yourself)
* **COCO** - what the pretrained detector was trained on (annotations are CC BY 4.0; images carry their Flickr licences).
* **UA-DETRAC**, **BDD100K**, **KITTI** - vehicle detection/tracking; typically research / non-commercial terms.
* **Roboflow Universe** vehicle datasets - licence differs per dataset (many CC BY 4.0, some not).
* **CADP** (Car Accident Detection and Prediction, CCTV-style clips), **DoTA** (dashcam anomaly dataset), **UCF-Crime** (contains a *Road Accidents* class) - accident video research datasets; several distribute links/metadata rather than the videos, and have research-use terms.
* No standard public dataset provides *visual severity* labels - you must label severity yourself (guidelines below).

## 1. Vehicle detector data
```bash
python training/prepare_dataset.py frames --videos my_videos/ --out datasets/raw/frames --every-s 1
# annotate datasets/raw/frames/images/*.jpg with LabelImg / CVAT / Roboflow, export YOLO format into datasets/raw/frames/labels/
python training/prepare_dataset.py yolo-split --src datasets/raw/frames          # group-wise split (frames of one video never cross splits)
python training/train_vehicle.py --epochs 50 --imgsz 640 --batch 8              # CPU: slow - consider Colab (training/colab_training.ipynb)
python training/evaluate.py vehicle --weights ai_models/vehicle_detection/yolo26n_finetuned.pt --save   # mAP, P, R on the TEST split
```
Annotation rules: tight box around the whole visible vehicle; label partially visible vehicles if > ~30 % visible; one box per vehicle; classes exactly `0 car 1 motorcycle 2 bus 3 truck` (vans/SUVs = car, auto-rickshaws: pick one convention and keep it); empty `.txt` file for frames with no vehicles. Augmentation (mosaic, HSV jitter, flips, scale/translate) is applied by Ultralytics during training.

## 2. Accident model data
Create `datasets/raw/accident_manifest.csv`:
```csv
video,label,accident_start_s
clips/crash_001.mp4,accident,12.4
clips/normal_traffic_007.mp4,normal,
```
`accident_start_s` = the second the first vehicle-to-vehicle/vehicle-to-object impact is visible. Then:
```bash
python training/prepare_dataset.py accident --manifest datasets/raw/accident_manifest.csv
python training/train_accident.py
python training/evaluate.py accident --save
```
Labelling of windows: positive = window ending in `[start, start+2 s]`; negative = windows ending before `start-0.5 s` and all windows of `normal` videos; ambiguous windows are dropped. Splits are **by video** (70/15/15, seed 42). Include plenty of hard negatives: dense traffic, queues, parked cars next to moving ones, lane changes, buses overlapping cars in the image.
Training prints the model's test precision/recall/F1 **next to the rule-only baseline on the same windows**, so you can see whether the model adds value. Metrics are written to `ai_models/accident_detection/metrics.json` and shown in Reports.

## 3. Severity data
`datasets/raw/severity_manifest.csv`:
```csv
video,event_time_s,severity
clips/crash_001.mp4,12.4,moderate
```
Suggested **visual** labelling guide (document your own and apply it consistently, ideally with 2 annotators):
* **minor** - low-speed contact, vehicles keep moving or stop within a second or two, no visible spin/rollover/debris.
* **moderate** - clear impact, abrupt stop or direction change of at least one vehicle, possibly vehicles blocking a lane.
* **severe** - high-speed impact, rollover/spin, vehicle displaced far, motorcycle/pedestrian-like vulnerable road user involved, fire/debris, vehicles stay stopped.
These labels describe *what the video looks like*, not medical outcome. You need at least ~30 training events with all three classes before `train_severity.py` will even run (it refuses smaller sets); far more is needed for a trustworthy model.
```bash
python training/prepare_dataset.py severity --manifest datasets/raw/severity_manifest.csv
python training/train_severity.py
```
Splits are stratified by class and grouped by video.

## Using the trained models
Weights land in `ai_models/accident_detection/accident_cnn_lstm.pt` and `ai_models/severity_classification/severity_xgb.json` (+ `_meta.json`). Restart the backend (or `POST /api/ml/reload` as admin). The Dashboard / Accident Detection page then reports the trained engine as active.
