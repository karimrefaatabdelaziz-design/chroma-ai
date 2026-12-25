# Browser-based manual ColorChecker review

The review page is a static HTML application at tools/manual_colorchecker_annotator.html. GitHub Pages hosts only that HTML file. The application does not contain the Imai photographs or detector overlays.

## Privacy and data flow

- Choose the original image folder with the browser's directory picker. The browser reads the selected files locally.
- The page computes SHA-256 fingerprints with the browser's Web Crypto API and creates a pending annotation template in memory.
- Images, fingerprints, and annotations are not sent to GitHub Pages or another server.
- Annotation progress is stored in browser local storage for the current Pages origin. Browser storage is a convenience, not a backup. Export JSON after each batch of five images.
- Exported JSON is downloaded to the user's device. It is never uploaded automatically.
- Detector overlays are optional and are revealed only after the current image has a complete manual review.

## Review workflow

1. Open the deployed review page over HTTPS.
2. Choose the folder containing the original photographs. The page lists image files in natural filename order and creates a SHA-256 fingerprint for every file.
3. Optionally choose the detector overlay folder. Keep overlays concealed while recording manual ground truth.
4. For each image, select orientation, mark the patch-matrix corners in the displayed order (patch 1, patch 6, patch 24, patch 19), verify every patch identity, enter uncertainty, reviewer ID, and notes, then set the result to Chart present.
5. If no chart can be verified, select Verified absent or Ambiguous and provide reviewer ID and a note. These states do not require corners or patch checks.
6. Export a JSON backup after each group of five images. Progress is also stored locally in that browser.
7. To resume, choose the image folder again and import the latest exported JSON. The export includes the filename and fingerprint for each selected file; verify that the fingerprints match the originals before using the record as ground truth.

The site does not transmit user-selected files or exported annotations. Do not place annotation exports in the repository unless their publication is separately intended and permitted.

## Deployment

.github/workflows/pages-review-app.yml stages only the annotator HTML into the Pages artifact. It does not package the repository, dataset directory, overlays, or annotation JSON.

For the first deployment, the repository owner may need to set **Settings → Pages → Build and deployment → Source → GitHub Actions**. Subsequent pushes to main that change the page or workflow deploy it automatically.
