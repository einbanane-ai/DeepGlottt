import type { MetadataRoute } from "next";

/** Installable app (PWA): add DeepGlottt to a phone's home screen from the https address. */
export default function manifest(): MetadataRoute.Manifest {
  return {
    id: "/languages",
    name: "DeepGlottt",
    short_name: "DeepGlottt",
    description: "Your languages: reviews, lessons, conversation and progress.",
    start_url: "/languages",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#fdfcf9",
    theme_color: "#fdfcf9",
    categories: ["education"],
    icons: [
      { src: "/pwa/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
      { src: "/pwa/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
      { src: "/pwa/maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
    shortcuts: [
      { name: "Languages", url: "/languages", icons: [{ src: "/pwa/icon-192.png", sizes: "192x192" }] },
      { name: "Shared words", url: "/languages/concepts", icons: [{ src: "/pwa/icon-192.png", sizes: "192x192" }] },
    ],
  };
}
