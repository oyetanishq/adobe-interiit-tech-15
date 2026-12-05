/** A graded FreeCAD model in 3D: drag to turn it, scroll to zoom. Loaded only when a CAD result is shown (three.js). */
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";

export default function StlViewer({ url }: { url: string }) {
	const host = useRef<HTMLDivElement>(null);
	const [state, setState] = useState<"loading" | "ready" | "failed">("loading");

	useEffect(() => {
		const el = host.current;
		if (!el) return;
		const dark = window.matchMedia("(prefers-color-scheme: dark)").matches;
		const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
		renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
		el.appendChild(renderer.domElement);

		const scene = new THREE.Scene();
		const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 1e6);
		scene.add(new THREE.AmbientLight(0xffffff, 0.95));
		const key = new THREE.DirectionalLight(0xffffff, 1.1);
		key.position.set(2, 3, 1.5);
		scene.add(key);
		const fill = new THREE.DirectionalLight(0xffffff, 0.35);
		fill.position.set(-2, -1, -1.5);
		scene.add(fill);
		const controls = new OrbitControls(camera, renderer.domElement);
		controls.enableDamping = true;

		const size = () => {
			const w = el.clientWidth;
			const h = el.clientHeight;
			renderer.setSize(w, h);
			camera.aspect = w / h;
			camera.updateProjectionMatrix();
		};
		size();
		const resize = new ResizeObserver(size);
		resize.observe(el);

		let frame = 0;
		const loop = () => {
			controls.update();
			renderer.render(scene, camera);
			frame = requestAnimationFrame(loop);
		};

		let cancelled = false;
		const disposables: { dispose(): void }[] = [];
		fetch(url, { credentials: "include" })
			.then((r) => (r.ok ? r.arrayBuffer() : Promise.reject(new Error(String(r.status)))))
			.then((buf) => {
				if (cancelled) return;
				const geometry = new STLLoader().parse(buf);
				geometry.computeVertexNormals();
				geometry.rotateX(-Math.PI / 2); // FreeCAD is Z-up, three.js Y-up
				geometry.center();
				geometry.computeBoundingBox();
				const box = geometry.boundingBox!;
				geometry.translate(0, -box.min.y, 0); // stand it on the grid
				const material = new THREE.MeshStandardMaterial({ color: 0xa9d4ee, metalness: 0.05, roughness: 0.6 });
				const edges = new THREE.EdgesGeometry(geometry, 20);
				const edgeMaterial = new THREE.LineBasicMaterial({ color: dark ? 0xd8d8dc : 0x1c1c1f });
				scene.add(new THREE.Mesh(geometry, material), new THREE.LineSegments(edges, edgeMaterial));
				disposables.push(geometry, material, edges, edgeMaterial);

				const sphere = new THREE.Sphere();
				new THREE.Box3().setFromBufferAttribute(geometry.getAttribute("position") as THREE.BufferAttribute).getBoundingSphere(sphere);
				const r = sphere.radius || 1;
				const grid = new THREE.GridHelper(r * 4, 20, dark ? 0x55565c : 0xa9abb3, dark ? 0x333438 : 0xdcdde2);
				scene.add(grid);
				disposables.push(grid.geometry, grid.material as THREE.Material);
				controls.target.copy(sphere.center);
				const dist = (r / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2))) * 0.8;
				camera.position.copy(sphere.center).add(new THREE.Vector3(1, 0.8, 1).normalize().multiplyScalar(dist));
				camera.near = dist / 100;
				camera.far = dist * 100;
				camera.updateProjectionMatrix();
				setState("ready");
				loop();
			})
			.catch(() => !cancelled && setState("failed"));

		return () => {
			cancelled = true;
			cancelAnimationFrame(frame);
			resize.disconnect();
			controls.dispose();
			disposables.forEach((d) => d.dispose());
			renderer.dispose();
			renderer.domElement.remove();
		};
	}, [url]);

	return (
		<div className="sim-3d" ref={host}>
			{state === "loading" && <p className="sim-3d-note">Loading the 3D view…</p>}
			{state === "failed" && <p className="sim-3d-note">The 3D view isn’t available any more. Submit the file again to see it.</p>}
			{state === "ready" && <p className="sim-3d-hint">Drag to turn · scroll to zoom</p>}
		</div>
	);
}
