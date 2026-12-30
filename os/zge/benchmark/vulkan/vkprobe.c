/* ZGE Vulkan 1.0 offscreen regression workload. No swapchain, no VSync.
 * One command buffer and one fence are deliberately serialized. The samples
 * include host recording, submit and wait. They are NOT GPU-only timestamps.
 */
#define _POSIX_C_SOURCE 200809L
#include <vulkan/vulkan.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <time.h>
#include "vert.h"
#include "frag.h"

enum { SETS=24, CUBES=32*18, SWEEPS=3, WARM=8, MAX_FRAMES=3600 };
#define INFO(t) .sType=VK_STRUCTURE_TYPE_##t
#define VK_OK(call) do { VkResult r_=(call); if(r_!=VK_SUCCESS){ \
    fprintf(stderr,"%s failed (VkResult %d)\n",#call,(int)r_); exit(1); } } while(0)
typedef struct { VkImage image; VkDeviceMemory mem; VkImageView view; } Target;
typedef struct { VkBuffer buf; VkDeviceMemory mem; } Buffer;
static VkPhysicalDevice gpu;
static VkDevice dev;
static VkQueue queue;
static VkCommandBuffer cmd;
static VkFence fence;
static VkExtent2D extent;
static const VkFormat format = VK_FORMAT_R8G8B8A8_UNORM;
static VkPhysicalDeviceMemoryProperties memory;
static void die(const char *msg) { fprintf(stderr,"vkprobe: %s\n",msg); exit(1); }

static uint64_t now_ns(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC,&ts)) die("clock_gettime");
    return (uint64_t)ts.tv_sec*UINT64_C(1000000000) + ts.tv_nsec;
}
static void json_name(const char *str) {
    putchar('"');
    for (const unsigned char *p=(const unsigned char*)str; *p; ++p) {
        if (*p=='"' || *p=='\\') putchar('\\');
        if (*p<32) printf("\\u%04x",*p); else putchar(*p);
    }
    putchar('"');
}
static int number(const char *s) {
    if (!s || !s[0] || strlen(s)>5 || strspn(s,"0123456789")!=strlen(s)) return -1;
    return atoi(s);
}
static uint32_t select_gpu(VkInstance instance) {
    uint32_t n=0, family=UINT32_MAX;
    VK_OK(vkEnumeratePhysicalDevices(instance,&n,NULL));
    if (!n) die("no Vulkan device");
    VkPhysicalDevice *cards=calloc(n,sizeof(*cards));
    if (!cards) die("allocation");
    VK_OK(vkEnumeratePhysicalDevices(instance,&n,cards));
    int best=-1;
    for (uint32_t i=0;i<n;++i) {
        VkPhysicalDeviceProperties p;
        vkGetPhysicalDeviceProperties(cards[i],&p);
        int score=p.deviceType==VK_PHYSICAL_DEVICE_TYPE_CPU ? 0 : 1;
        if (strstr(p.deviceName,"V3D")) score=2;
        uint32_t count=0;
        vkGetPhysicalDeviceQueueFamilyProperties(cards[i],&count,NULL);
        if (!count) continue;
        VkQueueFamilyProperties *props=calloc(count,sizeof(*props));
        if (!props) die("allocation");
        vkGetPhysicalDeviceQueueFamilyProperties(cards[i],&count,props);
        for (uint32_t j=0;j<count;++j) {
            if (props[j].queueCount && (props[j].queueFlags & VK_QUEUE_GRAPHICS_BIT) && score>best) {
                best=score; gpu=cards[i]; family=j;
            }
        }
        free(props);
    }
    free(cards);
    if (!gpu) die("no graphics queue");
    return family;
}
static VkDeviceMemory allocate(VkMemoryRequirements req, VkMemoryPropertyFlags flags) {
    for (uint32_t i=0;i<memory.memoryTypeCount;++i) {
        if ((req.memoryTypeBits & (1u<<i)) && (memory.memoryTypes[i].propertyFlags&flags)==flags) {
            VkDeviceMemory out;
            VkMemoryAllocateInfo ai={INFO(MEMORY_ALLOCATE_INFO),.allocationSize=req.size,.memoryTypeIndex=i};
            VK_OK(vkAllocateMemory(dev,&ai,NULL,&out));
            return out;
        }
    }
    die("no compatible memory type");
    return VK_NULL_HANDLE;
}
static Target target(VkFormat fmt, VkImageUsageFlags use, VkImageAspectFlags aspect) {
    Target t={0};
    VkImageCreateInfo ci={INFO(IMAGE_CREATE_INFO),.imageType=VK_IMAGE_TYPE_2D,.format=fmt,
        .extent={extent.width,extent.height,1},.mipLevels=1,.arrayLayers=1,.samples=VK_SAMPLE_COUNT_1_BIT,
        .tiling=VK_IMAGE_TILING_OPTIMAL,.usage=use,.sharingMode=VK_SHARING_MODE_EXCLUSIVE,
        .initialLayout=VK_IMAGE_LAYOUT_UNDEFINED};
    VK_OK(vkCreateImage(dev,&ci,NULL,&t.image));
    VkMemoryRequirements req;
    vkGetImageMemoryRequirements(dev,t.image,&req);
    t.mem=allocate(req,VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    VK_OK(vkBindImageMemory(dev,t.image,t.mem,0));
    VkImageViewCreateInfo vi={INFO(IMAGE_VIEW_CREATE_INFO),.image=t.image,.viewType=VK_IMAGE_VIEW_TYPE_2D,
        .format=fmt,.subresourceRange={aspect,0,1,0,1}};
    VK_OK(vkCreateImageView(dev,&vi,NULL,&t.view));
    return t;
}
static Buffer buffer(VkDeviceSize bytes, VkBufferUsageFlags usage) {
    Buffer b={0};
    VkBufferCreateInfo ci={INFO(BUFFER_CREATE_INFO),.size=bytes,.usage=usage,.sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    VK_OK(vkCreateBuffer(dev,&ci,NULL,&b.buf));
    VkMemoryRequirements req;
    vkGetBufferMemoryRequirements(dev,b.buf,&req);
    b.mem=allocate(req,VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
    VK_OK(vkBindBufferMemory(dev,b.buf,b.mem,0));
    return b;
}
static void free_buffer(Buffer b) {
    vkDestroyBuffer(dev,b.buf,NULL);
    vkFreeMemory(dev,b.mem,NULL);
}
static void free_target(Target t) {
    vkDestroyImageView(dev,t.view,NULL);
    vkDestroyImage(dev,t.image,NULL);
    vkFreeMemory(dev,t.mem,NULL);
}
static VkShaderModule shader(const uint32_t *data,size_t bytes) {
    VkShaderModuleCreateInfo ci={INFO(SHADER_MODULE_CREATE_INFO),.codeSize=bytes,.pCode=data};
    VkShaderModule mod;
    VK_OK(vkCreateShaderModule(dev,&ci,NULL,&mod));
    return mod;
}
static VkPipeline pipeline(VkPipelineLayout layout,VkRenderPass pass) {
    VkShaderModule vs=shader(cube_vs,sizeof cube_vs), fs=shader(cube_fs,sizeof cube_fs);
    VkPipelineShaderStageCreateInfo stages[]={
        {INFO(PIPELINE_SHADER_STAGE_CREATE_INFO),.stage=VK_SHADER_STAGE_VERTEX_BIT,.module=vs,.pName="main"},
        {INFO(PIPELINE_SHADER_STAGE_CREATE_INFO),.stage=VK_SHADER_STAGE_FRAGMENT_BIT,.module=fs,.pName="main"}};
    VkPipelineVertexInputStateCreateInfo vi={INFO(PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO)};
    VkPipelineInputAssemblyStateCreateInfo ia={INFO(PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO),
        .topology=VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
    VkViewport viewport={0,0,(float)extent.width,(float)extent.height,0,1};
    VkRect2D rect={{0,0},extent};
    VkPipelineViewportStateCreateInfo vp={INFO(PIPELINE_VIEWPORT_STATE_CREATE_INFO),
        .viewportCount=1,.pViewports=&viewport,.scissorCount=1,.pScissors=&rect};
    VkPipelineRasterizationStateCreateInfo rs={INFO(PIPELINE_RASTERIZATION_STATE_CREATE_INFO),
        .polygonMode=VK_POLYGON_MODE_FILL,.cullMode=VK_CULL_MODE_NONE,.lineWidth=1};
    VkPipelineMultisampleStateCreateInfo ms={INFO(PIPELINE_MULTISAMPLE_STATE_CREATE_INFO),
        .rasterizationSamples=VK_SAMPLE_COUNT_1_BIT};
    VkPipelineDepthStencilStateCreateInfo ds={INFO(PIPELINE_DEPTH_STENCIL_STATE_CREATE_INFO),
        .depthTestEnable=VK_TRUE,.depthWriteEnable=VK_TRUE,.depthCompareOp=VK_COMPARE_OP_LESS};
    VkPipelineColorBlendAttachmentState blend={.colorWriteMask=15};
    VkPipelineColorBlendStateCreateInfo cb={INFO(PIPELINE_COLOR_BLEND_STATE_CREATE_INFO),
        .attachmentCount=1,.pAttachments=&blend};
    VkGraphicsPipelineCreateInfo ci={INFO(GRAPHICS_PIPELINE_CREATE_INFO),.stageCount=2,.pStages=stages,
        .pVertexInputState=&vi,.pInputAssemblyState=&ia,.pViewportState=&vp,.pRasterizationState=&rs,
        .pMultisampleState=&ms,.pDepthStencilState=&ds,.pColorBlendState=&cb,.layout=layout,.renderPass=pass};
    VkPipeline pipe;
    VK_OK(vkCreateGraphicsPipelines(dev,VK_NULL_HANDLE,1,&ci,NULL,&pipe));
    vkDestroyShaderModule(dev,vs,NULL);
    vkDestroyShaderModule(dev,fs,NULL);
    return pipe;
}
static void record(void) {
    VK_OK(vkResetCommandBuffer(cmd,0));
    VkCommandBufferBeginInfo begin={INFO(COMMAND_BUFFER_BEGIN_INFO),.flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    VK_OK(vkBeginCommandBuffer(cmd,&begin));
}
static void submit(void) {
    VK_OK(vkEndCommandBuffer(cmd));
    VkSubmitInfo submit={INFO(SUBMIT_INFO),.commandBufferCount=1,.pCommandBuffers=&cmd};
    VK_OK(vkResetFences(dev,1,&fence));
    VK_OK(vkQueueSubmit(queue,1,&submit,fence));
    VK_OK(vkWaitForFences(dev,1,&fence,VK_TRUE,UINT64_C(30000000000)));
}
static uint64_t checksum(VkImage src, uint32_t *changed) {
    size_t bytes=(size_t)extent.width*extent.height*4u;
    Buffer b=buffer(bytes,VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    record();
    VkImageMemoryBarrier barrier={INFO(IMAGE_MEMORY_BARRIER),
        .srcAccessMask=VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT,.dstAccessMask=VK_ACCESS_TRANSFER_READ_BIT,
        .oldLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL,.newLayout=VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,
        .srcQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.dstQueueFamilyIndex=VK_QUEUE_FAMILY_IGNORED,.image=src,
        .subresourceRange={VK_IMAGE_ASPECT_COLOR_BIT,0,1,0,1}};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,VK_PIPELINE_STAGE_TRANSFER_BIT,
        0,0,NULL,0,NULL,1,&barrier);
    VkBufferImageCopy region={.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1},
        .imageExtent={extent.width,extent.height,1}};
    vkCmdCopyImageToBuffer(cmd,src,VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL,b.buf,1,&region);
    VkMemoryBarrier host={INFO(MEMORY_BARRIER),.srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT,
        .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(cmd,VK_PIPELINE_STAGE_TRANSFER_BIT,VK_PIPELINE_STAGE_HOST_BIT,0,1,&host,0,NULL,0,NULL);
    submit();
    void *mapped;
    VK_OK(vkMapMemory(dev,b.mem,0,bytes,0,&mapped));
    const uint8_t *p=mapped;
    uint64_t h=UINT64_C(14695981039346656037);
    for (size_t i=0;i<bytes;i++) h=(h^p[i])*UINT64_C(1099511628211);
    *changed=0;
    for (size_t i=0;i<bytes;i+=4) if (memcmp(p,p+i,4)) (*changed)++;
    vkUnmapMemory(dev,b.mem);
    free_buffer(b);
    if (*changed < bytes/40) die("rendered image has insufficient coverage");
    return h;
}

int main(int argc,char **argv) {
    int frames=60,height=720,layers=1;
    for (int i=1;i<argc;++i) {
        if (!strcmp(argv[i],"--heavy")) { layers=2; continue; }
        if (i+1>=argc) die("expected --height 720|1080 --frames 1..3600");
        if (!strcmp(argv[i],"--height")) height=number(argv[i+1]);
        else if (!strcmp(argv[i],"--frames")) frames=number(argv[i+1]);
        else die("expected --height 720|1080 --frames 1..3600");
        ++i;
    }
    if ((height!=720 && height!=1080) || frames<1 || frames>MAX_FRAMES)
        die("expected --height 720|1080 --frames 1..3600");
    extent=(VkExtent2D){height==720?1280u:1920u,(uint32_t)height};
    VkApplicationInfo app={INFO(APPLICATION_INFO),.pApplicationName="ZGE cubes",.apiVersion=VK_API_VERSION_1_0};
    VkInstanceCreateInfo ici={INFO(INSTANCE_CREATE_INFO),.pApplicationInfo=&app};
    VkInstance instance;
    VK_OK(vkCreateInstance(&ici,NULL,&instance));
    uint32_t family=select_gpu(instance);
    VkPhysicalDeviceProperties props;
    vkGetPhysicalDeviceProperties(gpu,&props);
    vkGetPhysicalDeviceMemoryProperties(gpu,&memory);
    float priority=1.0f;
    VkDeviceQueueCreateInfo qci={INFO(DEVICE_QUEUE_CREATE_INFO),.queueFamilyIndex=family,.queueCount=1,
        .pQueuePriorities=&priority};
    VkDeviceCreateInfo dci={INFO(DEVICE_CREATE_INFO),.queueCreateInfoCount=1,.pQueueCreateInfos=&qci};
    VK_OK(vkCreateDevice(gpu,&dci,NULL,&dev));
    vkGetDeviceQueue(dev,family,0,&queue);
    VkCommandPool pool;
    VkCommandPoolCreateInfo pci={INFO(COMMAND_POOL_CREATE_INFO),.queueFamilyIndex=family,
        .flags=VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VK_OK(vkCreateCommandPool(dev,&pci,NULL,&pool));
    VkCommandBufferAllocateInfo cai={INFO(COMMAND_BUFFER_ALLOCATE_INFO),.commandPool=pool,
        .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY,.commandBufferCount=1};
    VK_OK(vkAllocateCommandBuffers(dev,&cai,&cmd));
    VkFenceCreateInfo fci={INFO(FENCE_CREATE_INFO)};
    VK_OK(vkCreateFence(dev,&fci,NULL,&fence));

    const VkFormat depth_fmt=VK_FORMAT_D16_UNORM;
    Target color=target(format,VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT|VK_IMAGE_USAGE_TRANSFER_SRC_BIT,
                        VK_IMAGE_ASPECT_COLOR_BIT);
    Target depth=target(depth_fmt,VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT,VK_IMAGE_ASPECT_DEPTH_BIT);
    VkAttachmentDescription attachments[]={
        {.format=format,.samples=VK_SAMPLE_COUNT_1_BIT,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,
         .storeOp=VK_ATTACHMENT_STORE_OP_STORE,.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         .stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED,
         .finalLayout=VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL},
        {.format=depth_fmt,.samples=VK_SAMPLE_COUNT_1_BIT,.loadOp=VK_ATTACHMENT_LOAD_OP_CLEAR,
         .storeOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,.stencilLoadOp=VK_ATTACHMENT_LOAD_OP_DONT_CARE,
         .stencilStoreOp=VK_ATTACHMENT_STORE_OP_DONT_CARE,.initialLayout=VK_IMAGE_LAYOUT_UNDEFINED,
         .finalLayout=VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL}};
    VkAttachmentReference cr={0,VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
    VkAttachmentReference dr={1,VK_IMAGE_LAYOUT_DEPTH_STENCIL_ATTACHMENT_OPTIMAL};
    VkSubpassDescription sub={.pipelineBindPoint=VK_PIPELINE_BIND_POINT_GRAPHICS,
        .colorAttachmentCount=1,.pColorAttachments=&cr,.pDepthStencilAttachment=&dr};
    VkRenderPassCreateInfo rpi={INFO(RENDER_PASS_CREATE_INFO),.attachmentCount=2,.pAttachments=attachments,
        .subpassCount=1,.pSubpasses=&sub};
    VkRenderPass pass;
    VK_OK(vkCreateRenderPass(dev,&rpi,NULL,&pass));
    VkImageView views[]={color.view,depth.view};
    VkFramebufferCreateInfo fi={INFO(FRAMEBUFFER_CREATE_INFO),.renderPass=pass,.attachmentCount=2,
        .pAttachments=views,.width=extent.width,.height=extent.height,.layers=1};
    VkFramebuffer framebuffer;
    VK_OK(vkCreateFramebuffer(dev,&fi,NULL,&framebuffer));

    VkDescriptorSetLayoutBinding binding={.binding=15,.descriptorType=VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
        .descriptorCount=1,.stageFlags=VK_SHADER_STAGE_VERTEX_BIT};
    VkDescriptorSetLayoutCreateInfo li={INFO(DESCRIPTOR_SET_LAYOUT_CREATE_INFO),.bindingCount=1,.pBindings=&binding};
    VkDescriptorSetLayout layouts[SETS];
    VK_OK(vkCreateDescriptorSetLayout(dev,&li,NULL,&layouts[0]));
    for (unsigned i=1;i<SETS;i++) layouts[i]=layouts[0];
    VkDescriptorPoolSize slots={VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,SETS};
    VkDescriptorPoolCreateInfo di={INFO(DESCRIPTOR_POOL_CREATE_INFO),.maxSets=SETS,.poolSizeCount=1,.pPoolSizes=&slots};
    VkDescriptorPool descriptors;
    VK_OK(vkCreateDescriptorPool(dev,&di,NULL,&descriptors));
    VkDescriptorSetAllocateInfo alloc={INFO(DESCRIPTOR_SET_ALLOCATE_INFO),.descriptorPool=descriptors,
        .descriptorSetCount=SETS,.pSetLayouts=layouts};
    VkDescriptorSet sets[SETS];
    VK_OK(vkAllocateDescriptorSets(dev,&alloc,sets));
    VkDeviceSize alignment=props.limits.minUniformBufferOffsetAlignment;
    VkDeviceSize stride=(32+alignment-1)/alignment*alignment;
    Buffer ubo=buffer(SETS*stride,VK_BUFFER_USAGE_UNIFORM_BUFFER_BIT);
    void *mapped;
    VK_OK(vkMapMemory(dev,ubo.mem,0,SETS*stride,0,&mapped));
    for (unsigned i=0;i<SETS;i++) {
        const float mat[8]={0.14f+0.07f*(i%11),0.38f+0.06f*((i*7)%10),
            0.96f-0.09f*(i%8),1.f,i*0.19f,0.64f+0.03f*(i%6),0,0};
        memcpy((uint8_t*)mapped+i*stride,mat,sizeof mat);
        VkDescriptorBufferInfo bi={ubo.buf,i*stride,sizeof mat};
        VkWriteDescriptorSet write={INFO(WRITE_DESCRIPTOR_SET),.dstSet=sets[i],.dstBinding=15,
            .descriptorCount=1,.descriptorType=VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,.pBufferInfo=&bi};
        vkUpdateDescriptorSets(dev,1,&write,0,NULL);
    }
    vkUnmapMemory(dev,ubo.mem);
    VkPushConstantRange range={VK_SHADER_STAGE_VERTEX_BIT,0,sizeof(float)};
    VkPipelineLayoutCreateInfo plci={INFO(PIPELINE_LAYOUT_CREATE_INFO),.setLayoutCount=1,.pSetLayouts=layouts,
        .pushConstantRangeCount=1,.pPushConstantRanges=&range};
    VkPipelineLayout layout;
    VK_OK(vkCreatePipelineLayout(dev,&plci,NULL,&layout));
    VkPipeline pipe=pipeline(layout,pass);
    VkClearValue clears[]={{.color={{0.015f,0.027f,0.054f,1.f}}},{.depthStencil={1.f,0}}};
    VkRenderPassBeginInfo start={INFO(RENDER_PASS_BEGIN_INFO),.renderPass=pass,.framebuffer=framebuffer,
        .renderArea={{0,0},extent},.clearValueCount=2,.pClearValues=clears};
    uint64_t samples[MAX_FRAMES];
    for (int frame=-SWEEPS*WARM;frame<frames;++frame) {
        const float phase=frame<0 ? 6.2831853f*((frame+SWEEPS*WARM)%WARM)/WARM : 0.053f*frame;
        uint64_t t0=now_ns();
        record();
        vkCmdBeginRenderPass(cmd,&start,VK_SUBPASS_CONTENTS_INLINE);
        vkCmdBindPipeline(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,pipe);
        vkCmdPushConstants(cmd,layout,VK_SHADER_STAGE_VERTEX_BIT,0,sizeof phase,&phase);
        for (unsigned i=0;i<CUBES*(unsigned)layers;i++) {
            vkCmdBindDescriptorSets(cmd,VK_PIPELINE_BIND_POINT_GRAPHICS,layout,0,1,&sets[i%SETS],0,NULL);
            vkCmdDraw(cmd,36,1,0,layers == 2 ? (i + CUBES) % (2 * CUBES) : i);
        }
        vkCmdEndRenderPass(cmd);
        submit();
        uint64_t t1=now_ns();
        if (frame>=0) samples[frame]=(t1-t0+500)/1000;
    }
    uint32_t covered=0;
    uint64_t crc=checksum(color.image,&covered);
    VK_OK(vkDeviceWaitIdle(dev));
    vkDestroyCommandPool(dev,pool,NULL);
    vkDestroyFence(dev,fence,NULL);
    vkDestroyPipeline(dev,pipe,NULL);
    vkDestroyPipelineLayout(dev,layout,NULL);
    vkDestroyDescriptorPool(dev,descriptors,NULL);
    vkDestroyDescriptorSetLayout(dev,layouts[0],NULL);
    vkDestroyFramebuffer(dev,framebuffer,NULL);
    vkDestroyRenderPass(dev,pass,NULL);
    free_buffer(ubo);
    free_target(depth);
    free_target(color);
    vkDestroyDevice(dev,NULL);
    vkDestroyInstance(instance,NULL);
    printf("{\"heavy\":%s,\"renderer\":", layers==2 ? "true" : "false");
    json_name(props.deviceName);
    printf(",\"api\":\"vulkan\",\"width\":%u,\"height\":%u,\"frames\":%d,"
           "\"warmup_frames\":%d,\"warmup_sweeps\":%d,\"draw_calls_per_frame\":%d,\"descriptor_sets\":%d,"
           "\"offscreen\":true,\"timing\":\"record_submit_fence\",\"device_type\":%u,"
           "\"vendor_id\":%u,\"device_id\":%u,\"driver_version\":%u,"
           "\"checksum\":\"%016" PRIx64 "\",\"checksum_method\":\"fnv1a64_rgba8_last_frame\","
           "\"covered_pixels\":%u,\"samples_us\":[",
           extent.width,extent.height,frames,SWEEPS*WARM,SWEEPS,layers*CUBES,SETS,(unsigned)props.deviceType,
           props.vendorID,props.deviceID,props.driverVersion,crc,covered);
    for (int i=0;i<frames;i++) printf("%s%" PRIu64,i?",":"",samples[i]);
    puts("]}");
    return ferror(stdout) ? 1 : 0;
}
