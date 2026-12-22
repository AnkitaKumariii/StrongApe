/**
 * Shrink a photo in the browser before uploading it. Phone photos are often
 * 3-5 MB and 4000 px wide, but posts are shown about 600 px wide, so sending
 * them as-is makes uploads slow and every feed view download megabytes.
 *
 * Photos wider or taller than `maxSide` are scaled down and saved as JPEG.
 * PNGs (which may be transparent) and small images are left alone, and if
 * anything goes wrong the original file is returned unchanged.
 */
export async function shrinkImage(file: File, maxSide = 1600, quality = 0.85): Promise<File> {
  if (file.type !== "image/jpeg" && file.type !== "image/webp") return file
  if (typeof createImageBitmap !== "function") return file
  try {
    // "from-image" applies the photo's rotation, so portrait shots stay upright.
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" })
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height))
    if (scale === 1 && file.size < 1024 * 1024) {
      bitmap.close()
      return file
    }
    const width = Math.round(bitmap.width * scale)
    const height = Math.round(bitmap.height * scale)
    const canvas = document.createElement("canvas")
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext("2d")
    if (!ctx) {
      bitmap.close()
      return file
    }
    ctx.drawImage(bitmap, 0, 0, width, height)
    bitmap.close()
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", quality))
    if (!blob || blob.size >= file.size) return file
    const name = file.name.replace(/\.[^.]+$/, "") + ".jpg"
    return new File([blob], name, { type: "image/jpeg", lastModified: file.lastModified })
  } catch {
    return file
  }
}
