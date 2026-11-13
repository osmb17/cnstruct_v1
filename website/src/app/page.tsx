import Nav from "@/components/Nav";
import Hero from "@/components/Hero";
import ProductShowcase from "@/components/ProductShowcase";
import StandardsStrip from "@/components/StandardsStrip";
import ProConcept from "@/components/ProConcept";
import { DEMO } from "@/lib/demo";
import Problem from "@/components/Problem";
import HowItWorks from "@/components/HowItWorks";
import ThreeD from "@/components/ThreeD";
import Structures from "@/components/Structures";
import WhyCnstruct from "@/components/WhyCnstruct";
import Principles from "@/components/Principles";
import Market from "@/components/Market";
import DownloadSection from "@/components/DownloadSection";
import Footer from "@/components/Footer";

export default function Home() {
  return (
    <>
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-ink focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>
      <Nav />
      <main id="main-content" className="flex-1">
        <Hero />
        <ProductShowcase />
        <StandardsStrip />
        <ProConcept pro={DEMO.pro} />
        <Problem />
        <HowItWorks />
        <ThreeD />
        <Structures />
        <WhyCnstruct />
        <Principles />
        <Market />
        <DownloadSection />
      </main>
      <Footer />
    </>
  );
}
