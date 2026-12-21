import Image from "next/image";
import { Soup } from "lucide-react";
import { photoFor } from "@/lib/food";

/** A photo of this kind of dish. It fills its parent, and falls back to an icon. */
export default function FoodImage({ name, sizes }: { name: string; sizes: string }) {
  const photo = photoFor(name);
  if (!photo) return <span className="nophoto"><Soup aria-hidden="true" /></span>;
  return <Image src={photo} alt="" fill sizes={sizes} />;
}
