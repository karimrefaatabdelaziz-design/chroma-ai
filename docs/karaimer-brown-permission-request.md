# Draft: Colorimetric Camera Dataset access and reuse request

**Do not send automatically.** The official project page links to the 700-image dataset but does not state a license or other reuse terms. This draft asks the authors to confirm the conditions before CHROMA downloads, stores, analyzes, or republishes any payload.

## Draft email

**To:** Hakki Can Karaimer; Michael S. Brown

**Subject:** Permission and terms request: Colorimetric Camera Dataset for CHROMA validation

Dear Dr. Karaimer and Professor Brown,

I am developing CHROMA AI, an open-source color analysis and validation project. We are evaluating whether the Colorimetric Camera Dataset described with your CVPR 2018 paper, *Improving Color Reproduction Accuracy on Cameras*, can be used for an independent, reproducible validation of camera color processing.

The project page describes 700 images from four DSLRs and three smartphones, with camera-specific raw-RGB observations paired with colorimetrically calibrated linear ProPhoto RGB references. Before accessing or using the data, could you please clarify:

1. What license or terms of use apply to the dataset files and accompanying reference images/data?
2. May we download and retain the dataset locally for research and automated benchmarking?
3. May we publish aggregate measurements, code, and small visualizations derived from the data? Are there restrictions on including any source image crops or overlays in a public report?
4. Is attribution to the CVPR 2018 paper and project page sufficient, and is there a required dataset citation?
5. Are the paired linear ProPhoto RGB references intended to be treated as colorimetric target values for the corresponding camera frames? Please point us to the relevant encoding, white-point/observer conditions, and any processing or calibration notes needed for a valid comparison.
6. Are there camera, illumination, or sample-level groupings we should preserve for independent train/validation/test splits?

We will keep camera decoding, camera-specific input transforms, technical normalization, and any later creative processing separate. We will not describe the data as proof of absolute accuracy beyond the documented reference conditions, and we will not publish the image payload unless expressly permitted.

Thank you for clarifying the applicable terms and the scientifically appropriate use of the reference data.

Best regards,

CHROMA AI project team

## Addressing

The official project page lists `karaimer (at) eecs.yorku.ca` and `mbrown (at) eecs.yorku.ca`. Verify current addresses and institutional requirements before sending.

## References reviewed

- [Official project page](https://karaimer.github.io/camera-color/)
- [Karaimer and Brown, CVPR 2018 paper](https://doi.org/10.1109/CVPR.2018.00674)
- [Michael S. Brown's datasets page](https://www.eecs.yorku.ca/~mbrown/datasets.html)
