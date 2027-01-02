extends Node
# In-process ProjectSettings autoload. Godot owns the renderer and all presentation.
class Audit extends CompositorEffect:
	signal observed(internal: Vector2i, target: Vector2i, shading: bool)
	var sent := false

	func _init():
		effect_callback_type = EFFECT_CALLBACK_TYPE_POST_OPAQUE

	func _render_callback(_type, data):
		if not sent:
			var buffers := data.get_render_scene_buffers() as RenderSceneBuffersRD
			sent = true
			observed.emit.call_deferred(buffers.get_internal_size(), buffers.get_target_size(),
				buffers.has_texture(&"VRS", &"texture"))


var cfg: Dictionary
var win: Window
var camera: Camera3D
var player: Node3D
var scale_height: int
var frame := 0
var measured := false
var report := {}
var samples := []
var average := 0.0
var dwell := 0
var generation := 0
var previous := Vector3.ZERO
var original := false
var rs := RenderingServer


func _ready():
	cfg = JSON.parse_string(OS.get_environment("NB_PLATFORMER"))
	measured = cfg.report != ""
	original = cfg.preset == "original"
	scale_height = int(cfg.height)
	process_mode = PROCESS_MODE_ALWAYS
	win = get_window()
	var screen := win.current_screen
	var extent := DisplayServer.screen_get_size(screen)
	if not cfg.borderless or extent.x>1920 or extent.y>1080:
		win.mode = Window.MODE_WINDOWED
		win.max_size = Vector2i(1920,1080)
		if cfg.borderless:
			win.borderless = true
			win.size = extent.min(win.max_size)
			win.position = DisplayServer.screen_get_position(screen)
	if cfg.borderless:
		win.borderless = true
	var rd := rs.get_rendering_device()
	if not rd or rs.get_current_rendering_method() != "forward_plus" or rs.get_current_rendering_driver_name() != "d3d12":
		fail("D3D12 Forward+ required")
		return
	report = {"gpu": rs.get_video_adapter_name(), "queue": rd.get_frame_delay(),
		"profiles": [], "samples": samples, "driver": rs.get_current_rendering_driver_name()}
	if cfg.queue and report.queue != 2:
		fail("The requested queue size was not applied")
		return
	if measured or cfg.preset == "adaptive":
		rs.viewport_set_measure_render_time(win.get_viewport_rid(), true)
	if cfg.vrs:
		print("VRS diagnostic only. No verified D3D12 rate image binding.")
		var map := Image.create(120,68,false,Image.FORMAT_RGBA8)
		map.fill(Color(0.5,0.5,0))
		map.fill_rect(Rect2i(12,7,96,54),Color.BLACK)
		win.vrs_texture = ImageTexture.create_from_image(map)
		win.vrs_mode = Viewport.VRS_TEXTURE
	if not measured:
		win.focus_exited.connect(suspend)
		win.focus_entered.connect(resume)
		get_tree().auto_accept_quit = false
		win.close_requested.connect(finish)
	call_deferred("attach")


func attach():
	if cfg.borderless:
		win.size = DisplayServer.screen_get_size(win.current_screen).min(Vector2i(1920,1080))
		win.position = DisplayServer.screen_get_position(win.current_screen)
	camera = win.get_camera_3d()
	player = get_tree().current_scene.get_node("Player")
	if not camera or camera.compositor:
		fail("Requires an available camera compositor")
		return
	previous = player.global_position
	win.size_changed.connect(configure)
	configure()


func suspend():
	get_tree().paused = true


func resume():
	get_tree().paused = false
	if camera:
		camera.reset_physics_interpolation()
		configure()


func fail(message):
	printerr("Platformer error: ", message)
	set_process(false)
	get_tree().quit(2)


func configure():
	if win.size.x < 2 or win.size.y < 2 or win.mode == Window.MODE_MINIMIZED:
		return
	generation += 1
	var scale := 1.0 if cfg.scaler == "native" else (scale_height+0.01)/1080.0
	var expected := Vector2i(Vector2(win.size)*scale)
	if not original:
		win.scaling_3d_mode = {"linear": Viewport.SCALING_3D_MODE_BILINEAR,
			"native": Viewport.SCALING_3D_MODE_BILINEAR, "fsr": Viewport.SCALING_3D_MODE_FSR,
			"fsr2": Viewport.SCALING_3D_MODE_FSR2}[cfg.scaler]
		win.scaling_3d_scale = scale
	if cfg.vrs:
		win.vrs_update_mode = Viewport.VRS_UPDATE_ONCE
	var audit := Audit.new()
	audit.observed.connect(confirmed.bind(generation, expected), CONNECT_ONE_SHOT)
	var probe := Compositor.new()
	probe.compositor_effects = [audit]
	camera.compositor = probe
	dwell = 0
	average = 0


func confirmed(internal: Vector2i, target: Vector2i, shading: bool, epoch: int, expected: Vector2i):
	if epoch != generation:
		return
	camera.compositor = null
	if internal != expected or target != win.size or shading != cfg.vrs:
		fail("Unsupported scene/target/VRS attachment: %s -> %s / %s" % [internal,target,shading])
		return
	report.profiles.append([frame,internal.x,internal.y,target.x,target.y,shading])
	print("Platformer 3D | %s %s | %s -> %s | %s | VRS attachment %s | queue %d | vsync %d | NPU off" %
		[report.gpu,report.driver,internal,target,cfg.scaler,shading,report.queue,DisplayServer.window_get_vsync_mode()])


func stop_audio():
	for sound in get_tree().current_scene.find_children("*", "AudioStreamPlayer3D", true, false):
		sound.stop()
	get_tree().current_scene.process_mode = PROCESS_MODE_DISABLED


func finish():
	set_process(false)
	if get_tree().current_scene:
		stop_audio()
		await get_tree().create_timer(0.12, true, false, true).timeout
	get_tree().quit()


func _input(event):
	if event.is_action_pressed("ui_cancel"):
		finish()


func _process(_delta):
	if not player or get_tree().paused:
		return
	frame += 1
	if cfg.lifecycle:
		if frame == 12:
			win.size = Vector2i(1280,720)
		if frame == 24:
			suspend()
			resume()
			win.size = Vector2i(1600,900)
		if frame == 44:
			if report.profiles.size()<3:
				fail("Missing resize callbacks")
				return
			finish()
			return
	var rid := win.get_viewport_rid()
	var gpu := 0.0
	if measured or cfg.preset == "adaptive":
		gpu = rs.viewport_get_measured_render_time_gpu(rid)
	if cfg.preset == "adaptive" and gpu > 0:
		average = gpu if not average else lerpf(average, gpu, 0.1)
		dwell += 1
		if dwell >= 45 and ((average > 17 and scale_height == 900) or (average < 11 and scale_height == 720)):
			scale_height = 720 if scale_height == 900 else 900
			configure()
	var pos := player.global_position
	if previous.distance_to(pos)>5 and cfg.scaler=="fsr2":
		# Invalidate host history on a respawn. No external history is retained.
		camera.reset_physics_interpolation()
		win.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
		configure()
	previous = pos
	if not measured:
		return
	var end := 48+int(cfg.frames)
	if frame == 5:
		Input.action_press("move_forward")
	if frame == 51:
		Input.action_press("jump")
	if frame == 65:
		Input.action_release("jump")
	if frame == 76:
		Input.action_press("shoot")
	if frame == 79:
		Input.action_release("shoot")
	if frame == 95:
		Input.action_release("move_forward")
	samples.append([Time.get_ticks_usec(),Time.get_unix_time_from_system(),
		rs.viewport_get_measured_render_time_cpu(rid),gpu,pos.x,pos.y,pos.z])
	if frame == end+8:
		await rs.frame_post_draw
		if win.get_texture().get_image().save_png(cfg.report+".png") != OK:
			fail("Could not capture validation frame")
		stop_audio()
	if frame == end+28:
		if report.profiles.is_empty():
			fail("Missing render scene confirmation")
			return
		var output := FileAccess.open(cfg.report+".json",FileAccess.WRITE)
		if not output:
			fail("Cannot save measurements")
			return
		output.store_string(JSON.stringify(report, "", true, true))
		output.close()
		# Retain the tracked PID while PresentMon drains, outside the measured window.
		OS.delay_msec(5500)
		get_tree().quit()
