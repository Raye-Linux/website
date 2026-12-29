import { HomePage } from "@/components/home-page";
import { homeMetadata } from "@/lib/metadata";
export const metadata = homeMetadata("en", { canonical: "/en/", ogUrl: "/" });
export default function Page() { return <HomePage locale="en" />; }
